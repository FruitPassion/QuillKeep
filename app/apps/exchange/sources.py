"""The files to import: a folder on the server, or an archive that was sent.

Both are read the same way, as a ``Vault``: paths with ``/`` for separator, relative to the top of
the folder, and a way to read each file. Hidden files and folders (``.obsidian``, ``.git``,
``.trash``) and what macOS adds to an archive are left out, and so is anything that would lead out
of the folder (``..``, an absolute path, a link).
"""

import os
import posixpath
import unicodedata
import zipfile
from collections.abc import Callable
from pathlib import Path

from django.utils.translation import gettext as _

# Notes are read as text in memory; an image is stored (and limited) by the image upload itself.
MAX_NOTE_BYTES = 2 * 1024 * 1024
# What an archive may hold once unpacked: protects the server from a "zip bomb".
MAX_UNPACKED_BYTES = 1024 * 1024 * 1024
MAX_FILES = 50_000

NOTE_SUFFIXES = {".md", ".markdown"}
IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg", ".gif", ".webp"}


class ImportProblem(Exception):
    """Something the person importing can fix; the message says what."""


def _wanted(path: str) -> bool:
    """False for a hidden file or folder, for what leads out of the folder, and for what macOS
    puts in an archive."""
    parts = path.split("/")
    return (
        bool(path)
        and not path.startswith("/")
        and all(part and part != ".." and not part.startswith(".") for part in parts)
        and parts[0] != "__MACOSX"
    )


def _nfc(path: str) -> str:
    return unicodedata.normalize("NFC", path)


class Vault:
    """The files of a folder, by path."""

    def __init__(self, readers: dict[str, Callable[[], bytes]], sizes: dict[str, int]):
        # Names as they are typed: a file written on a Mac may hold "é" as "e" and an accent,
        # which no link would find.
        self._readers = {_nfc(path): reader for path, reader in readers.items()}
        self.sizes = {_nfc(path): size for path, size in sizes.items()}

    @property
    def paths(self) -> list[str]:
        return sorted(self._readers)

    def __contains__(self, path: str) -> bool:
        return path in self._readers

    def read(self, path: str) -> bytes:
        return self._readers[path]()

    # -- construction -----------------------------------------------------------------------

    @classmethod
    def from_files(cls, files: dict[str, bytes]) -> "Vault":
        """Files already in memory, by path."""
        kept = {path: data for path, data in files.items() if _wanted(path)}
        return cls(
            {path: (lambda data=data: data) for path, data in kept.items()},
            {path: len(data) for path, data in kept.items()},
        )

    @classmethod
    def from_folder(cls, folder: str | Path) -> "Vault":
        root = Path(folder)
        if not root.is_dir():
            raise ImportProblem(_("%(path)s is not a folder.") % {"path": root})
        readers: dict[str, Callable[[], bytes]] = {}
        sizes: dict[str, int] = {}
        for here, subfolders, names in os.walk(root, followlinks=False):
            subfolders[:] = [name for name in subfolders if not name.startswith(".")]
            for name in names:
                file = Path(here, name)
                path = file.relative_to(root).as_posix()
                if not _wanted(path) or file.is_symlink() or not file.is_file():
                    continue
                readers[path] = file.read_bytes
                sizes[path] = file.stat().st_size
                if len(readers) > MAX_FILES:
                    raise ImportProblem(_("This folder holds too many files."))
        return cls(readers, sizes)

    @classmethod
    def from_zip(cls, archive) -> "Vault":
        """``archive``: a path, or a file object, of a ZIP archive."""
        try:
            zipped = zipfile.ZipFile(archive)
        except (zipfile.BadZipFile, OSError):
            raise ImportProblem(_("This file is not a ZIP archive.")) from None
        entries = {}
        for info in zipped.infolist():
            path = posixpath.normpath(info.filename.replace("\\", "/"))
            if info.is_dir() or not _wanted(path):
                continue
            entries[path] = info
        if len(entries) > MAX_FILES:
            raise ImportProblem(_("This archive holds too many files."))
        if sum(info.file_size for info in entries.values()) > MAX_UNPACKED_BYTES:
            raise ImportProblem(_("This archive is too large once unpacked."))

        # An archive of a folder holds that folder: the pages start inside it.
        tops = {path.split("/")[0] for path in entries}
        strip = len(tops) == 1 and all("/" in path for path in entries)

        def reader(info: zipfile.ZipInfo) -> Callable[[], bytes]:
            return lambda: zipped.read(info)

        readers, sizes = {}, {}
        for path, info in entries.items():
            name = path.split("/", 1)[1] if strip else path
            if _wanted(name):
                readers[name] = reader(info)
                sizes[name] = info.file_size
        return cls(readers, sizes)


def decode(data: bytes) -> str:
    """A note as text: UTF-8 (with or without BOM), else the Windows encoding of Western Europe,
    and line ends made uniform."""
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = data.decode("cp1252", errors="replace")
    return text.replace("\r\n", "\n").replace("\r", "\n")
