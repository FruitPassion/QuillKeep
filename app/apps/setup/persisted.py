"""Values generated once and stored in a file (secret key, setup token).

Pure Python on purpose: ``settings/base.py`` imports it before Django is configured.
"""

import os
import tempfile
from collections.abc import Callable
from pathlib import Path


def load_or_create(path: Path, make: Callable[[], str]) -> str:
    """Return the value stored in ``path``, creating it with ``make()`` on first use.

    The value is written to a temporary file then hard-linked to ``path``: the link is
    atomic and fails if ``path`` exists, so concurrent processes never end up with
    different values, nor read a half-written file. The loser of the race simply reads
    the winner's file. The file is only readable by its owner.
    """
    path = Path(path)
    try:
        return path.read_text().strip()
    except FileNotFoundError:
        pass

    path.parent.mkdir(parents=True, exist_ok=True)
    value = make()
    fd, tmp_name = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.")
    try:
        with os.fdopen(fd, "w") as handle:
            handle.write(value)
        os.chmod(tmp_name, 0o600)
        try:
            os.link(tmp_name, path)
        except FileExistsError:
            return path.read_text().strip()
        return value
    finally:
        os.unlink(tmp_name)
