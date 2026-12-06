import fcntl
import io
import os
import sqlite3
import tarfile
import tempfile
import time
from pathlib import Path
from unittest import mock

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group, Permission
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import override_settings
from django.urls import reverse

from setup import backup, status
from setup.models import InstanceSettings
from setup.tests.utils import InstanceTestCase, make_settings

User = get_user_model()
URL = "admin:setup_instancesettings_backup"
DAY = 86400


class InstanceDirTestCase(InstanceTestCase):
    """A small instance in a folder of its own: the database of the tests is in memory, so the
    functions are given the folder and the file."""

    def setUp(self):
        make_settings()
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.data = Path(folder.name)
        self.db = self.data / "db.sqlite3"
        connection = sqlite3.connect(self.db)
        connection.execute("PRAGMA journal_mode=WAL")
        connection.execute("CREATE TABLE django_migrations (id integer, name text)")
        connection.execute("CREATE TABLE notes (id integer primary key, body text)")
        connection.execute("INSERT INTO notes(body) VALUES ('first')")
        connection.commit()
        self.connection = connection  # kept open, as the application keeps its own
        self.addCleanup(connection.close)
        (self.data / "media").mkdir()
        (self.data / "media" / "map.png").write_bytes(b"not really a picture")
        (self.data / "secret_key").write_text("s3cret")
        (self.data / "setup_token").write_text("token")

    def names(self, archive):
        with tarfile.open(archive, "r:gz") as tar:
            return set(tar.getnames())

    def extract(self, archive, into):
        with tarfile.open(archive, "r:gz") as tar:
            tar.extractall(into, filter="data")
        return Path(into)

    def notes(self, db):
        connection = sqlite3.connect(db)
        try:
            return [
                row[0]
                for row in connection.execute("SELECT body FROM notes ORDER BY id")
            ]
        finally:
            connection.close()


class ArchiveTests(InstanceDirTestCase):
    def archive(self):
        out = io.BytesIO()
        backup.write_archive(out, self.data, self.db)
        out.seek(0)
        return out

    def test_it_holds_the_database_the_uploads_and_the_key(self):
        with tarfile.open(fileobj=self.archive(), mode="r:gz") as tar:
            names = set(tar.getnames())
        self.assertEqual(
            names, {"db.sqlite3", "media", "media/map.png", "secret_key"}
        )  # no log of the database, no token, no backups

    def test_the_database_is_a_consistent_copy_made_while_it_is_written_to(self):
        self.connection.execute(
            "INSERT INTO notes(body) VALUES ('second')"
        )  # in the log only
        self.connection.commit()
        self.assertTrue((self.data / "db.sqlite3-wal").exists())
        out = self.archive()
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        with tarfile.open(fileobj=out, mode="r:gz") as tar:
            tar.extractall(folder.name, filter="data")
        self.assertEqual(
            self.notes(Path(folder.name) / "db.sqlite3"), ["first", "second"]
        )

    def test_the_snapshot_leaves_nothing_behind(self):
        self.archive()
        leftovers = [p.name for p in (self.data / "backups").iterdir()]
        self.assertEqual(leftovers, [])

    def test_the_stream_gives_the_same_archive(self):
        chunks = list(backup.stream_archive(self.data, self.db))
        with tarfile.open(fileobj=io.BytesIO(b"".join(chunks)), mode="r:gz") as tar:
            self.assertIn("media/map.png", tar.getnames())

    def test_the_end_of_the_stream_is_told_only_when_all_was_sent(self):
        done = []
        stream = backup.stream_archive(
            self.data, self.db, on_done=lambda: done.append(1)
        )
        next(stream)
        self.assertEqual(done, [])
        stream.close()  # the browser went away
        self.assertEqual(done, [])
        list(backup.stream_archive(self.data, self.db, on_done=lambda: done.append(1)))
        self.assertEqual(done, [1])

    def test_a_failure_cuts_the_stream_short_instead_of_ending_it_normally(self):
        with mock.patch.object(
            backup, "snapshot_database", side_effect=sqlite3.OperationalError("boom")
        ):
            with (
                self.assertLogs("setup.backup", "ERROR"),
                self.assertRaises(backup.BackupError),
            ):
                list(backup.stream_archive(self.data, self.db))


class CopiesTests(InstanceDirTestCase):
    def test_a_copy_is_private_and_complete(self):
        path = backup.create_backup(data=self.data, db_path=self.db)
        self.assertTrue(
            path.name.startswith("quillkeep-") and path.name.endswith(".tar.gz")
        )
        self.assertEqual(path.stat().st_mode & 0o777, 0o600)
        self.assertEqual((self.data / "backups").stat().st_mode & 0o777, 0o700)
        self.assertIn("db.sqlite3", self.names(path))
        self.assertFalse(list((self.data / "backups").glob("*.part")))

    def test_the_oldest_copies_are_removed(self):
        for number in range(5):
            name = (
                self.data / "backups" / f"quillkeep-2026010{number + 1}-000000.tar.gz"
            )
            (self.data / "backups").mkdir(exist_ok=True)
            name.write_bytes(b"x")
        backup.create_backup(keep=3, data=self.data, db_path=self.db)
        kept = sorted(p.name for p in (self.data / "backups").glob("quillkeep-*"))
        self.assertEqual(len(kept), 3)
        self.assertNotIn("quillkeep-20260101-000000.tar.gz", kept)

    def test_the_copies_taken_before_a_restoration_are_never_removed(self):
        (self.data / "backups").mkdir()
        safety = self.data / "backups" / "before-restore-20250101-000000.tar.gz"
        safety.write_bytes(b"x")
        backup.create_backup(keep=1, data=self.data, db_path=self.db)
        backup.create_backup(keep=1, data=self.data, db_path=self.db)
        self.assertTrue(safety.exists())

    def test_a_failed_copy_leaves_no_partial_file(self):
        with mock.patch.object(
            backup, "snapshot_database", side_effect=sqlite3.OperationalError("boom")
        ):
            with self.assertRaises(sqlite3.OperationalError):
                backup.create_backup(data=self.data, db_path=self.db)
        self.assertEqual(list((self.data / "backups").iterdir()), [])

    @override_settings(BACKUP_KEEP=2)
    def test_the_default_comes_from_the_setting(self):
        (self.data / "backups").mkdir()
        for number in range(3):
            (
                self.data / "backups" / f"quillkeep-2026010{number + 1}-000000.tar.gz"
            ).write_bytes(b"x")
        backup.create_backup(data=self.data, db_path=self.db)
        self.assertEqual(len(list((self.data / "backups").glob("quillkeep-*"))), 2)

    def test_what_was_last_backed_up(self):
        state = backup.last_backups(self.data)
        self.assertEqual(
            (state.saved_ts, state.downloaded_ts, state.newest_ts), (None, None, None)
        )
        backup.create_backup(data=self.data, db_path=self.db)
        backup.record("download", self.data)
        state = backup.last_backups(self.data)
        self.assertEqual(state.copies, 1)
        self.assertGreater(state.saved_size, 0)
        self.assertIsNotNone(state.downloaded_ts)


class SchedulerTests(InstanceDirTestCase):
    def run_if_due(self):
        return backup.run_if_due(self.data, self.db)

    def test_nothing_is_done_unless_the_option_is_on(self):
        self.assertIsNone(self.run_if_due())
        self.assertEqual(backup.last_backups(self.data).copies, 0)

    def test_a_copy_is_made_when_there_is_none(self):
        make_settings(auto_backup=True)
        InstanceSettings.objects.get(pk=1).save()
        self.assertIsNotNone(self.run_if_due())
        self.assertEqual(backup.last_backups(self.data).copies, 1)

    def test_a_recent_copy_is_enough(self):
        make_settings(auto_backup=True)
        InstanceSettings.objects.get(pk=1).save()
        self.run_if_due()
        self.assertIsNone(self.run_if_due())
        self.assertEqual(backup.last_backups(self.data).copies, 1)

    def test_a_copy_older_than_a_day_is_replaced(self):
        make_settings(auto_backup=True)
        InstanceSettings.objects.get(pk=1).save()
        first = self.run_if_due()
        old = time.time() - DAY - 60
        os.utime(first, (old, old))
        self.assertIsNotNone(self.run_if_due())

    def test_only_one_process_works_at_a_time(self):
        make_settings(auto_backup=True)
        InstanceSettings.objects.get(pk=1).save()
        (self.data / "backups").mkdir()
        with open(self.data / "backups" / ".lock", "w") as other:
            fcntl.flock(other, fcntl.LOCK_EX)
            self.assertIsNone(self.run_if_due())
        self.assertEqual(backup.last_backups(self.data).copies, 0)

    def test_the_environment_can_force_it(self):
        with override_settings(INSTANCE_OVERRIDES={"auto_backup": True}):
            self.assertIsNotNone(self.run_if_due())


class RestoreTests(InstanceDirTestCase):
    def make_archive(self):
        return backup.create_backup(data=self.data, db_path=self.db)

    def test_everything_comes_back(self):
        archive = self.make_archive()
        self.connection.execute("INSERT INTO notes(body) VALUES ('after the backup')")
        self.connection.commit()
        self.connection.close()
        (self.data / "media" / "map.png").write_bytes(b"changed")
        (self.data / "media" / "new.png").write_bytes(b"new")
        (self.data / "secret_key").write_text("other")

        safety = backup.restore_archive(archive, self.data, self.db)

        self.assertEqual(self.notes(self.db), ["first"])
        self.assertEqual(
            (self.data / "media" / "map.png").read_bytes(), b"not really a picture"
        )
        self.assertFalse((self.data / "media" / "new.png").exists())
        self.assertEqual((self.data / "secret_key").read_text(), "s3cret")
        self.assertFalse((self.data / "setup_token").exists())  # not part of a backup
        self.assertTrue(archive.exists())  # the copies of the server are kept
        self.assertFalse(
            [p for p in self.data.iterdir() if p.name.startswith(".restore-")]
        )
        # What was replaced is kept in a copy of its own.
        self.assertTrue(safety.name.startswith("before-restore-"))
        before = self.extract(safety, self.data / "elsewhere")
        self.assertEqual(
            self.notes(before / "db.sqlite3"), ["first", "after the backup"]
        )

    def test_it_restores_into_an_empty_folder(self):
        archive = self.make_archive()
        with tempfile.TemporaryDirectory() as empty:
            safety = backup.restore_archive(
                archive, Path(empty), Path(empty) / "db.sqlite3"
            )
            self.assertIsNone(safety)  # nothing there to keep
            self.assertEqual(self.notes(Path(empty) / "db.sqlite3"), ["first"])
            self.assertTrue((Path(empty) / "media" / "map.png").exists())

    def assert_untouched(self):
        self.assertEqual(self.notes(self.db), ["first"])
        self.assertEqual((self.data / "secret_key").read_text(), "s3cret")
        self.assertFalse(list((self.data / "backups").glob("before-restore-*")))

    def forged(self, members):
        path = self.data / "forged.tar.gz"
        with tarfile.open(path, "w:gz") as tar:
            for name, content in members:
                info = tarfile.TarInfo(name)
                info.size = len(content)
                tar.addfile(info, io.BytesIO(content))
        return path

    def test_a_file_that_is_not_an_archive_is_refused(self):
        junk = self.data / "junk.tar.gz"
        junk.write_bytes(b"this is not an archive")
        with self.assertRaisesMessage(backup.BackupError, "not a usable backup"):
            backup.restore_archive(junk, self.data, self.db)
        self.assertEqual(self.notes(self.db), ["first"])

    def test_an_archive_without_a_database_is_refused(self):
        archive = self.forged([("media/a.png", b"x")])
        with self.assertRaisesMessage(backup.BackupError, "no db.sqlite3"):
            backup.restore_archive(archive, self.data, self.db)
        self.assertEqual(self.notes(self.db), ["first"])

    def test_a_damaged_database_is_refused(self):
        archive = self.forged([("db.sqlite3", b"garbage" * 100)])
        with self.assertRaises(backup.BackupError):
            backup.restore_archive(archive, self.data, self.db)
        self.assertEqual(self.notes(self.db), ["first"])

    def test_a_database_that_is_not_an_instance_is_refused(self):
        other = self.data / "other.sqlite3"
        connection = sqlite3.connect(other)
        connection.execute("CREATE TABLE t (a)")
        connection.commit()
        connection.close()
        archive = self.forged([("db.sqlite3", other.read_bytes())])
        with self.assertRaisesMessage(backup.BackupError, "not the one of an instance"):
            backup.restore_archive(archive, self.data, self.db)

    def test_an_archive_cannot_write_outside_the_folder(self):
        good = self.make_archive()
        with tarfile.open(good, "r:gz") as tar:
            database = tar.extractfile("db.sqlite3").read()
        archive = self.forged([("db.sqlite3", database), ("../escaped.txt", b"x")])
        with self.assertRaises(backup.BackupError):
            backup.restore_archive(archive, self.data, self.db)
        self.assertFalse((self.data.parent / "escaped.txt").exists())
        self.assertEqual(self.notes(self.db), ["first"])

    def test_a_missing_file_is_said(self):
        with self.assertRaisesMessage(backup.BackupError, "No such file"):
            backup.restore_archive(self.data / "nope.tar.gz", self.data, self.db)


class CommandTests(InstanceDirTestCase):
    def test_backup_makes_a_copy_and_says_where(self):
        out = io.StringIO()
        with (
            mock.patch.object(backup, "data_dir", return_value=self.data),
            mock.patch.object(backup, "database_path", return_value=self.db),
        ):
            call_command("backup", stdout=out)
        self.assertEqual(backup.last_backups(self.data).copies, 1)
        self.assertIn("quillkeep-", out.getvalue())
        self.assertIn("private", out.getvalue())

    def test_keep_must_be_positive(self):
        with self.assertRaises(CommandError):
            call_command("backup", keep=0)

    def test_restore_asks_for_confirmation(self):
        with self.assertRaisesMessage(CommandError, "--yes"):
            call_command("restore", "whatever.tar.gz")

    def test_restore_reports_a_bad_archive_as_a_command_error(self):
        with self.assertRaises(CommandError):
            call_command("restore", str(self.data / "nope.tar.gz"), yes=True)

    def test_restore_round_trip(self):
        archive = backup.create_backup(data=self.data, db_path=self.db)
        self.connection.close()
        (self.data / "secret_key").write_text("changed")
        out = io.StringIO()
        with (
            mock.patch.object(backup, "data_dir", return_value=self.data),
            mock.patch.object(backup, "database_path", return_value=self.db),
        ):
            call_command("restore", str(archive), yes=True, stdout=out)
        self.assertEqual((self.data / "secret_key").read_text(), "s3cret")
        self.assertIn("Restored", out.getvalue())


class DownloadTests(InstanceDirTestCase):
    def setUp(self):
        super().setUp()
        self.client_data = override_settings(DATA_DIR=self.data)
        self.client_data.enable()
        self.addCleanup(self.client_data.disable)
        patch = mock.patch.object(backup, "database_path", return_value=self.db)
        patch.start()
        self.addCleanup(patch.stop)
        self.superuser = User.objects.create_superuser("root", "r@example.com", "pw")

    def staff(self, *permissions):
        user = User.objects.create_user("staff", "s@example.com", "pw", is_staff=True)
        for codename in permissions:
            user.user_permissions.add(Permission.objects.get(codename=codename))
        self.client.force_login(user)
        return user

    def test_it_is_a_post(self):
        self.client.force_login(self.superuser)
        self.assertEqual(self.client.get(reverse(URL)).status_code, 405)

    def test_visitors_are_sent_to_sign_in(self):
        response = self.client.post(reverse(URL))
        self.assertEqual(response.status_code, 302)

    def test_the_settings_permission_is_not_enough(self):
        self.staff("change_instancesettings", "view_instancesettings")
        self.assertEqual(self.client.post(reverse(URL)).status_code, 403)

    def test_whoever_has_the_permission_gets_the_archive(self):
        self.staff("download_backup", "view_instancesettings")
        response = self.client.post(reverse(URL))
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.streaming)
        self.assertEqual(response["Content-Type"], "application/gzip")
        self.assertRegex(
            response["Content-Disposition"],
            r'attachment; filename="quillkeep-\d{8}-\d{6}\.tar\.gz"',
        )
        self.assertIn("no-store", response["Cache-Control"])
        self.assertEqual(response["X-Accel-Buffering"], "no")
        content = b"".join(response.streaming_content)
        with tarfile.open(fileobj=io.BytesIO(content), mode="r:gz") as tar:
            self.assertIn("db.sqlite3", tar.getnames())
            self.assertIn("media/map.png", tar.getnames())

    def test_the_download_is_remembered_once_it_is_complete(self):
        self.client.force_login(self.superuser)
        response = self.client.post(reverse(URL))
        self.assertIsNone(backup.last_backups(self.data).downloaded_ts)
        b"".join(response.streaming_content)
        self.assertIsNotNone(backup.last_backups(self.data).downloaded_ts)

    def test_nothing_is_kept_on_the_server(self):
        self.client.force_login(self.superuser)
        b"".join(self.client.post(reverse(URL)).streaming_content)
        self.assertEqual(backup.last_backups(self.data).copies, 0)

    def test_the_permission_can_be_given_to_a_group(self):
        from django.contrib.auth.models import Permission as P

        self.assertTrue(
            P.objects.filter(
                content_type__app_label="setup", codename="download_backup"
            ).exists()
        )
        group = Group.objects.create(name="Keepers")
        group.permissions.add(P.objects.get(codename="download_backup"))
        self.assertEqual(group.permissions.count(), 1)


class StatusTests(InstanceDirTestCase):
    def setUp(self):
        super().setUp()
        patch = override_settings(DATA_DIR=self.data)
        patch.enable()
        self.addCleanup(patch.disable)

    def rows(self, **overrides):
        from setup.services import get_instance_settings

        config = get_instance_settings()
        if overrides:
            from dataclasses import replace

            config = replace(config, **overrides)
        sections = {s.title: s for s in status.collect(config)}
        return {r.label: r for r in sections["Backup"].rows}

    def age(self, path, seconds):
        old = time.time() - seconds
        os.utime(path, (old, old))

    def test_no_backup_at_all_is_flagged(self):
        rows = self.rows()
        self.assertEqual(rows["Last backup"].value, "never")
        self.assertEqual(rows["Last backup"].level, status.WARN)
        self.assertEqual(rows["Automatic backup"].value, "off")

    def test_a_recent_backup_is_fine(self):
        backup.create_backup(data=self.data, db_path=self.db)
        rows = self.rows()
        self.assertEqual(rows["Last backup"].level, status.OK)
        self.assertNotEqual(rows["Copy kept on the server"].value, "-")
        self.assertEqual(rows["Last download"].value, "-")

    def test_a_download_counts_as_a_backup(self):
        backup.record("download", self.data)
        self.assertEqual(self.rows()["Last backup"].level, status.OK)

    def test_an_old_backup_is_flagged(self):
        path = backup.create_backup(data=self.data, db_path=self.db)
        self.age(path, 8 * DAY)
        self.assertEqual(self.rows()["Last backup"].level, status.WARN)

    def test_an_automatic_backup_that_does_not_run_is_flagged(self):
        path = backup.create_backup(data=self.data, db_path=self.db)
        self.age(path, 3 * DAY)
        self.assertEqual(
            self.rows()["Automatic backup"].level, status.INFO
        )  # it is off
        late = self.rows(auto_backup=True)["Automatic backup"]
        self.assertEqual(late.level, status.WARN)
        self.age(path, DAY // 2)
        self.assertEqual(
            self.rows(auto_backup=True)["Automatic backup"].level, status.INFO
        )

    def test_the_page_shows_the_button_only_with_the_permission(self):
        user = User.objects.create_user("staff", "s@example.com", "pw", is_staff=True)
        for codename in ("change_instancesettings", "view_instancesettings"):
            user.user_permissions.add(Permission.objects.get(codename=codename))
        self.client.force_login(user)
        url = reverse("admin:setup_instancesettings_status")
        self.assertNotContains(self.client.get(url), reverse(URL))
        user.user_permissions.add(Permission.objects.get(codename="download_backup"))
        user = User.objects.get(
            pk=user.pk
        )  # the permissions are cached on the instance
        self.client.force_login(user)
        self.assertContains(self.client.get(url), reverse(URL))
