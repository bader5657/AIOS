import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
BACKUP = ROOT / "scripts/admin/aios_daily_backup.sh"
SCRIPT = ROOT / "scripts/admin/aios_restore_test.sh"

FAKE_DOCKER = """#!/bin/bash
# Stands in for docker; records the arguments it was called with.
echo "$*" >> "$FAKE_DOCKER_LOG"
case "$*" in
  *pg_dumpall*) echo "-- roles" ;;
  *"pg_restore --list"*) cat > /dev/null ;;
  *pg_dump*) printf 'PGDMP-fake' ;;
  "rm -f aios-restore-test") ;;
  run*) [[ "$*" == *"--network none"* ]] || exit 98 ;;
  "logs aios-restore-test") echo "PostgreSQL init process complete; ready for start up." ;;
  *"pg_restore -U postgres"*) [[ "$(cat)" == PGDMP-fake ]] ;;
  *"aios-restore-test psql"*) cat > /dev/null; echo "${FAKE_RESTORED:-customers=2 products=5}" ;;
  *psql*) cat > /dev/null; echo "customers=2 products=5" ;;
  *) exit 99 ;;
esac
"""


class RestoreTestScriptTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        documents = self.tmp / "data/documents/images"
        documents.mkdir(parents=True)
        (documents / "photo.jpg").write_bytes(b"jpeg")
        runtime_env = self.tmp / "runtime.env"
        runtime_env.write_text("TELEGRAM_BOT_TOKEN=secret\n")
        postgres_env = self.tmp / "postgres.env"
        postgres_env.write_text("POSTGRES_PASSWORD=secret\n")
        docker = self.tmp / "docker"
        docker.write_text(FAKE_DOCKER)
        docker.chmod(0o755)
        self.log = self.tmp / "docker.log"
        self.env = dict(
            os.environ,
            AIOS_BACKUP_ROOT=str(self.tmp / "backups"),
            AIOS_BACKUP_DOCUMENT_ROOT=str(self.tmp / "data/documents"),
            AIOS_BACKUP_RUNTIME_ENV=str(runtime_env),
            AIOS_BACKUP_POSTGRES_ENV=str(postgres_env),
            AIOS_BACKUP_DOCKER=str(docker),
            AIOS_RESTORE_TEST_WAIT="0",
            AIOS_STATUS_DIR=str(self.tmp / "status"),
            FAKE_DOCKER_LOG=str(self.log),
        )
        made = subprocess.run(["bash", str(BACKUP)], env=self.env, capture_output=True, text=True, timeout=60)
        self.assertEqual(made.returncode, 0, made.stderr)

    def tearDown(self):
        subprocess.run(["rm", "-rf", str(self.tmp)], check=True)

    def run_script(self, **extra):
        return subprocess.run(["bash", str(SCRIPT)], env={**self.env, **extra},
                              capture_output=True, text=True, timeout=60)

    def test_the_newest_backup_restores_and_matches(self):
        result = self.run_script()
        self.assertEqual(result.returncode, 0, result.stderr)
        for line in ("SIDIK OK", "PULIH OK", "TABEL ASLI 2 PULIH 2", "ISI SAMA", "DOKUMEN BACKUP 1 ASLI 1",
                     "PENGATURAN SAMA", "PERCOBAAN DIHAPUS"):
            self.assertIn(line, result.stdout)
        self.assertNotIn("secret", result.stdout + result.stderr)
        calls = self.log.read_text()
        self.assertIn("--network none", calls)
        self.assertTrue(calls.rstrip().endswith("rm -f aios-restore-test"))
        record = json.loads((self.tmp / "status/pemulihan.json").read_text())
        self.assertTrue(record["same"])
        self.assertIn("TERCATAT", result.stdout)

    def test_a_difference_is_listed(self):
        result = self.run_script(FAKE_RESTORED="customers=1 products=5")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("BEDA", result.stdout)
        self.assertIn("customers=1", result.stdout)
        self.assertFalse(json.loads((self.tmp / "status/pemulihan.json").read_text())["same"])

    def test_a_damaged_backup_stops_before_restoring(self):
        [backup] = [p for p in (self.tmp / "backups").iterdir() if not p.name.startswith(".")]
        (backup / "aios-db.dump").write_bytes(b"rusak")
        result = self.run_script()
        self.assertNotEqual(result.returncode, 0)
        self.assertNotIn("PULIH OK", result.stdout)
        self.assertNotIn("run -d", self.log.read_text().split("pg_restore --list")[-1])


if __name__ == "__main__":
    unittest.main()
