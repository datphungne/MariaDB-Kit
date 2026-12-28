"""Contract and unit tests for MariaDB-KIT."""
from __future__ import annotations

import importlib.util
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from lib import labs_data, progress


class TestCatalogAndAssets(unittest.TestCase):
    def test_catalog_has_every_lab_and_exercise(self):
        self.assertEqual(labs_data.MAX_LAB, 11)
        self.assertEqual(len(labs_data.LABS), 11)
        total = 0
        seen_ids = set()
        for idx, lab in enumerate(labs_data.LABS, start=1):
            self.assertEqual(lab["id"], idx)
            self.assertTrue(lab["title"])
            self.assertTrue(lab["subtitle"])
            expected = 7 if idx == 8 else 4  # backup & restore goes deeper
            self.assertEqual(len(lab["exercises"]), expected, f"Lab {idx}")
            for ex in lab["exercises"]:
                total += 1
                self.assertNotIn(ex["id"], seen_ids)
                seen_ids.add(ex["id"])
                for field in ("title", "knowledge", "mission", "pass_when", "check_cmd", "hint", "docs", "solution"):
                    self.assertTrue(str(ex.get(field, "")).strip(), f"{ex['id']} missing {field}")
                self.assertIsInstance(ex["docs"], list)
                self.assertGreater(len(ex["docs"]), 0, f"{ex['id']} must have at least one doc link")
                for doc in ex["docs"]:
                    self.assertTrue(doc.get("title"), f"{ex['id']} doc missing title")
                    self.assertTrue(
                        str(doc.get("url", "")).startswith("https://mariadb.com/docs/"),
                        f"{ex['id']} docs must cite official mariadb.com/docs: {doc}",
                    )
        self.assertEqual(total, 47)

    def test_lab5_marked_as_focus(self):
        lab5 = labs_data.get_lab(5)
        self.assertTrue(lab5["focus"])
        summary = labs_data.catalog_summary()
        self.assertEqual(summary["totalLabs"], 11)
        self.assertEqual(summary["totalExercises"], 47)
        self.assertEqual(len(summary["labs"]), 11)
        self.assertEqual(summary["labs"][4]["code"], "LAB 05")
        self.assertTrue(summary["labs"][4]["focus"])

    def test_static_and_docker_assets_present(self):
        required = [
            "compose.yaml",
            "Dockerfile",
            "README.md",
            "docker/conf/primary.cnf",
            "docker/conf/replica1.cnf",
            "docker/conf/replica2.cnf",
            "web/terminal.bashrc",
            "web/server/app.py",
            "web/server/requirements.txt",
            "web/static/index.html",
            "web/static/style.css",
            "web/static/app.js",
            "web/static/vendor/xterm.js",
            "web/static/vendor/xterm.css",
            "web/static/vendor/addon-fit.js",
        ]
        for rel in required:
            p = ROOT / rel
            self.assertTrue(p.exists() and p.stat().st_size > 0, f"Missing or empty: {rel}")

    def test_ocean_theme_not_cka_purple(self):
        css = (ROOT / "web/static/style.css").read_text(encoding="utf-8")
        self.assertIn("#0B2545", css)
        self.assertIn("#0284C7", css)
        self.assertNotIn("#7653d6", css.lower())


class TestProgressPersistence(unittest.TestCase):
    def test_record_and_load_progress(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            with mock.patch.object(progress, "ANSWERS_ROOT", tmp_path), mock.patch.object(
                progress, "PROGRESS_FILE", tmp_path / "progress.json"
            ):
                self.assertEqual(progress.load(), [])
                progress.record_results(
                    [
                        {"id": "1.1", "status": "PASS"},
                        {"id": "1.2", "status": "FAIL"},
                        {"id": "5.1", "status": "PASS"},
                    ]
                )
                self.assertEqual(progress.load(), ["1.1", "5.1"])
                # Progress is cumulative across runs so passing labs stay recorded
                progress.record_results(
                    [
                        {"id": "1.1", "status": "FAIL"},
                        {"id": "1.2", "status": "PASS"},
                    ]
                )
                self.assertEqual(progress.load(), ["1.1", "1.2", "5.1"])


@unittest.skipUnless(importlib.util.find_spec("pymysql"), "pymysql not installed in host Python")
class TestReplicationLabSetup(unittest.TestCase):
    def test_replicas_start_without_local_transactions(self):
        """Anything a replica writes itself during setup makes GTID replication fail (error 1948)."""
        from lib import lab_runner

        with mock.patch.object(lab_runner.db, "execute_many_sql") as run, \
                mock.patch.object(lab_runner.nodes, "reset_cluster"):
            self.assertTrue(lab_runner.run_setup(5, lambda line: None))
        for node in ("replica1", "replica2"):
            sql = [statement for call in run.call_args_list if call.args[0] == node for statement in call.args[1]]
            last_write = max(i for i, statement in enumerate(sql) if statement.startswith("DROP"))
            self.assertIn("RESET MASTER", sql[last_write:])
            self.assertIn("SET GLOBAL gtid_slave_pos = ''", sql[last_write:])


class TestSolutionsReadLikeAPersonTyping(unittest.TestCase):
    def test_no_scripting_tricks_in_solutions(self):
        scripting = ("$(", "<<", "set -e", "awk ", "&&", "| m-", "| mariadb")
        offenders = [
            f"{ex['id']}: {token}"
            for lab in labs_data.LABS
            for ex in lab["exercises"]
            for token in scripting
            # piping is the technique itself in PITR replay (8.4) and streamed backup (8.6)
            if token in ex["solution"] and not (token.startswith("| ") and ex["id"] in ("8.4", "8.6"))
        ]
        self.assertEqual(offenders, [])


@unittest.skipUnless(importlib.util.find_spec("pymysql"), "pymysql required")
class TestBackupGrading(unittest.TestCase):
    def test_backups_prepared_by_mariadb_12_3_are_accepted(self):
        import tempfile
        from lib import ops_runner

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for name, kind, start in (("full", "log-applied", 0), ("inc1", "incremental", 100)):
                (root / name).mkdir()
                (root / name / "mariadb_backup_checkpoints").write_text(
                    f"backup_type = {kind}\nfrom_lsn = {start}\nto_lsn = 200\n")
            with mock.patch.object(ops_runner, "BACKUP", root):
                self.assertTrue(ops_runner._g81()[0])
                self.assertTrue(ops_runner._g83()[0])


HAS_FASTAPI = (
    importlib.util.find_spec("fastapi") is not None
    and importlib.util.find_spec("httpx") is not None
    and importlib.util.find_spec("markdown_it") is not None
    and importlib.util.find_spec("pymysql") is not None
)


@unittest.skipUnless(HAS_FASTAPI, "FastAPI/httpx/pymysql/markdown_it not installed in host Python")
class TestWebServerContract(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from fastapi.testclient import TestClient
        from web.server import app as server_mod

        cls.server_mod = server_mod
        cls.client = TestClient(server_mod.app)

    def test_health_and_curriculum(self):
        r = self.client.get("/api/health")
        self.assertEqual(r.status_code, 200)
        self.assertTrue(r.json()["ok"])

        c = self.client.get("/api/curriculum")
        self.assertEqual(c.status_code, 200)
        self.assertEqual(len(c.json()["labs"]), 11)

    def test_lab_endpoints_and_bounds(self):
        for lab_id in range(1, 12):
            r = self.client.get(f"/api/lab/{lab_id}")
            self.assertEqual(r.status_code, 200)
            body = r.json()
            self.assertEqual(body["id"], lab_id)
            self.assertEqual(len(body["exercises"]), 7 if lab_id == 8 else 4)
        self.assertEqual(self.client.get("/api/lab/0").status_code, 400)
        self.assertEqual(self.client.get("/api/lab/99").status_code, 400)

    def test_csrf_same_origin_enforced(self):
        r = self.client.post(
            "/api/action",
            json={"action": "doctor", "lab": 1},
            headers={"host": "127.0.0.1:8766", "origin": "http://evil.example"},
        )
        self.assertEqual(r.status_code, 403)


if __name__ == "__main__":
    unittest.main()
