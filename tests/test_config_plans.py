import os
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from src.config import PROJECT_ROOT, data_seed, experiment_int, postgres_dsn, sqlite_path
from src.plans import save_query_plan


class ConfigTests(unittest.TestCase):
    def test_environment_values_and_cli_overrides(self):
        values = {
            "PG_SMALL_DSN": "dbname=small",
            "POSTGRES_DSN": "dbname=generic",
            "SQLITE_LARGE_PATH": "custom/large.sqlite3",
            "DATA_SEED_SMALL": "17",
            "DATA_SEED": "99",
            "BENCHMARK_RUNS": "9",
        }
        with patch.dict(os.environ, values, clear=True):
            self.assertEqual(postgres_dsn("small"), "dbname=small")
            self.assertEqual(postgres_dsn("large"), "dbname=generic")
            self.assertEqual(postgres_dsn("small", "dbname=cli"), "dbname=cli")
            self.assertEqual(sqlite_path("large"), PROJECT_ROOT / "custom/large.sqlite3")
            self.assertEqual(data_seed("small"), 17)
            self.assertEqual(data_seed("large"), 99)
            self.assertEqual(data_seed("large", 142), 142)
            self.assertEqual(experiment_int("BENCHMARK_RUNS", 7, 1), 9)

    def test_invalid_integer_setting_is_reported(self):
        with patch.dict(os.environ, {"BENCHMARK_RUNS": "zero"}, clear=True):
            with self.assertRaisesRegex(ValueError, "BENCHMARK_RUNS must be an integer"):
                experiment_int("BENCHMARK_RUNS", 7, 1)


class PlanTests(unittest.TestCase):
    def test_saves_sqlite_query_plan(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            destination = Path(temp_dir) / "plans" / "Q1.txt"
            connection = sqlite3.connect(":memory:")
            connection.execute("CREATE TABLE sample (id INTEGER PRIMARY KEY)")

            plan = save_query_plan(
                connection.cursor(),
                "sqlite",
                "SELECT * FROM sample WHERE id = ?",
                (1,),
                destination,
            )

            self.assertIn("sample", plan)
            self.assertEqual(destination.read_text(encoding="utf-8"), plan + "\n")
            connection.close()

    def test_saves_postgresql_query_plan(self):
        class FakeCursor:
            def execute(self, sql, params):
                self.sql = sql
                self.params = params

            def fetchall(self):
                return [("Seq Scan on sample",)]

        with tempfile.TemporaryDirectory() as temp_dir:
            destination = Path(temp_dir) / "plans" / "Q1.txt"
            cursor = FakeCursor()
            plan = save_query_plan(cursor, "pg", "SELECT %s", (1,), destination)

            self.assertEqual(cursor.sql, "EXPLAIN (ANALYZE, BUFFERS) SELECT %s")
            self.assertEqual(cursor.params, (1,))
            self.assertEqual(plan, "Seq Scan on sample")
            self.assertEqual(destination.read_text(encoding="utf-8"), plan + "\n")


if __name__ == "__main__":
    unittest.main()
