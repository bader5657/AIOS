import os
import stat
import subprocess
import tempfile
import time
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[3] / "scripts/admin/aios_daily_backup.sh"

FAKE_DOCKER = """#!/bin/bash
# Stands in for `docker exec`; records the arguments it was called with.
echo "$*" >> "$FAKE_DOCKER_LOG"
case "$*" in
  *pg_dumpall*) echo "-- roles" ;;
  *pg_dump*) [[ -n "$FAKE_DUMP_FAIL" ]] && exit 1; printf 'PGDMP-fake' ;;
  *"pg_restore --list"*) [[ "$(cat)" == PGDMP-fake ]] ;;
  *) exit 99 ;;
esac
"""


class DailyBackupScriptTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.root = self.tmp / "backups"
        documents = self.tmp / "data/documents/images"
        documents.mkdir(parents=True)
        (documents / "photo.jpg").write_bytes(b"jpeg")
        self.runtime_env = self.tmp / "runtime.env"
        self.runtime_env.write_text("TELEGRAM_BOT_TOKEN=secret\n")
        self.postgres_env = self.tmp / "postgres.env"
        self.postgres_env.write_text("POSTGRES_PASSWORD=secret\n")
        docker = self.tmp / "docker"
        docker.write_text(FAKE_DOCKER)
        docker.chmod(0o755)
        self.log = self.tmp / "docker.log"
        self.env = dict(
            os.environ,
            AIOS_BACKUP_ROOT=str(self.root),
            AIOS_BACKUP_DOCUMENT_ROOT=str(self.tmp / "data/documents"),
            AIOS_BACKUP_RUNTIME_ENV=str(self.runtime_env),
            AIOS_BACKUP_POSTGRES_ENV=str(self.postgres_env),
            AIOS_BACKUP_DOCKER=str(docker),
            AIOS_BACKUP_KEEP_DAYS="3",
            FAKE_DOCKER_LOG=str(self.log),
        )

    def tearDown(self):
        subprocess.run(["rm", "-rf", str(self.tmp)], check=True)

    def run_script(self, **extra):
        return subprocess.run(
            ["bash", str(SCRIPT)], env={**self.env, **extra},
            capture_output=True, text=True, timeout=60,
        )

    def backups(self):
        return sorted(p for p in self.root.iterdir() if not p.name.startswith("."))

    def test_creates_private_verified_backup_without_printing_secrets(self):
        result = self.run_script()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("BACKUP OK", result.stdout)
        self.assertNotIn("secret", result.stdout + result.stderr)
        [backup] = self.backups()
        names = sorted(p.name for p in backup.iterdir())
        self.assertEqual(
            names,
            ["SHA256SUMS", "aios-db.dump", "aios-roles.sql", "documents.tar.gz", "postgres.env",
             "runtime.env"],
        )
        self.assertEqual(stat.S_IMODE(self.root.stat().st_mode), 0o700)
        for path in backup.iterdir():
            self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o600, path.name)
        listing = subprocess.run(
            ["tar", "-tzf", str(backup / "documents.tar.gz")],
            capture_output=True, text=True, check=True,
        ).stdout
        self.assertIn("documents/images/photo.jpg", listing)
        check = subprocess.run(
            ["sha256sum", "-c", "SHA256SUMS"], cwd=backup, capture_output=True, text=True,
        )
        self.assertEqual(check.returncode, 0, check.stdout)
        # Credentials never appear on the docker command line.
        self.assertNotIn("password", self.log.read_text().lower())

    def test_failed_dump_leaves_no_backup_and_fails(self):
        result = self.run_script(FAKE_DUMP_FAIL="1")
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(list(self.root.iterdir()), [])

    def test_old_backups_are_pruned_and_recent_ones_kept(self):
        self.root.mkdir(mode=0o700)
        now = time.time()
        for name, age_days in (("20260101-021700", 10), ("20260102-021700", 1)):
            folder = self.root / name
            folder.mkdir()
            os.utime(folder, (now - age_days * 86400, now - age_days * 86400))
        for name in ("keep-me", "20abcdef-abcdef", "20260101-021700-old"):
            unrelated = self.root / name
            unrelated.mkdir()
            os.utime(unrelated, (now - 30 * 86400, now - 30 * 86400))

        result = self.run_script()
        self.assertEqual(result.returncode, 0, result.stderr)
        names = [p.name for p in self.backups()]
        self.assertNotIn("20260101-021700", names)
        self.assertIn("20260102-021700", names)
        for name in ("keep-me", "20abcdef-abcdef", "20260101-021700-old"):
            self.assertIn(name, names)
        self.assertEqual(len(names), 5)
        self.assertIn("kept=2", result.stdout)

    def test_missing_runtime_env_or_documents_fails_without_backup(self):
        cases = (
            {"AIOS_BACKUP_RUNTIME_ENV": str(self.tmp / "absent.env")},
            {"AIOS_BACKUP_DOCUMENT_ROOT": str(self.tmp / "absent-documents")},
            {"AIOS_BACKUP_POSTGRES_ENV": str(self.tmp / "absent-postgres.env")},
        )
        for extra in cases:
            with self.subTest(extra=extra):
                result = self.run_script(**extra)
                self.assertEqual(result.returncode, 3)
                self.assertNotIn("BACKUP OK", result.stdout)
                self.assertEqual(self.backups(), [])

    def test_invalid_retention_is_rejected(self):
        for value in ("0", "-1", "abc", "1000"):
            with self.subTest(value=value):
                result = self.run_script(AIOS_BACKUP_KEEP_DAYS=value)
                self.assertEqual(result.returncode, 2)


if __name__ == "__main__":
    unittest.main()
