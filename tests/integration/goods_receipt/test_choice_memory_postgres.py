"""Memori pilihan (migration 0031, rencana M2) against a real disposable
PostgreSQL, with the runtime role's grants. Made-up words only.
"""
from pathlib import Path
import sys
import unittest

import psycopg
from psycopg import sql

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_goods_receipt_postgres as base  # noqa: E402

from core.adapters.postgres_goods_receipt import PostgresGoodsReceiptTransactions  # noqa: E402
from core.app.choice_memory import NOT_READY, ChoiceMemory  # noqa: E402
from core.app.customer_registration import Actor  # noqa: E402
from core.app.goods_receipt import operator_reference  # noqa: E402

OWNER = base.OWNER
ADMIN = Actor(8, 8, "private", False)
UP = (base.MIGRATIONS / "0031_choice_memories.up.sql").read_text()
DOWN = (base.MIGRATIONS / "0031_choice_memories.down.sql").read_text()
GRANTS = (base.ROOT / "scripts/admin/choice_memory_runtime_role.sql").read_text()
FORM = "Supplier: Contoh Jya\nNo. Surat Jalan: SJ-01\nBarang:\nInner EF Batlle EF; 500 lembar"


class ChoiceMemoryPostgresTests(unittest.TestCase):
    setUpClass = base.GoodsReceiptPostgresTests.__dict__["setUpClass"]
    admin = base.GoodsReceiptPostgresTests.admin
    query = base.GoodsReceiptPostgresTests.query

    def setUp(self):
        base.GoodsReceiptPostgresTests.setUp(self)
        self.memory = ChoiceMemory(PostgresGoodsReceiptTransactions(self.dsn))
        with self.admin() as connection:
            connection.execute("INSERT INTO business_members (telegram_user_id, role, status, display_name, "
                               "requested_at, decided_at) VALUES (8, 'admin', 'active', 'Admin Uji', now(), now())")
        self.assertEqual([reply.text for reply in self.memory.handle(OWNER, "ingatan")], [NOT_READY])
        with self.admin() as connection:
            connection.execute(UP)
            connection.execute(GRANTS.replace("aios_goods_receipt_runtime", '"' + self.role + '"'))

    def tearDown(self):
        with self.admin() as connection:
            if connection.execute("SELECT to_regclass('choice_memories')").fetchone()[0] is not None:
                connection.execute(DOWN)
        base.GoodsReceiptPostgresTests.tearDown(self)

    def teach(self, text, actor=OWNER):
        (ask,) = self.memory.handle(actor, text)
        return self.memory.press(actor, ask.buttons[0][1])[0].text

    def test_teach_list_recall_use_and_forget(self):
        self.assertIn("✅ Diingat", self.teach("ingat Batlle EF = Battle EF"))
        self.assertIn("✅ Diingat", self.teach("ingat supplier Contoh Jya = Contoh Jaya"))
        self.assertIn("(sebelumnya \"Battle EF\")", self.teach("ingat batlle ef = Battle EF 2"))
        self.assertEqual(self.query("SELECT read_text, read_key, chosen_text, kind, created_by_actor_reference, "
                                    "use_count FROM choice_memories ORDER BY kind"),
                         [("batlle ef", "batlle ef", "Battle EF 2", "ejaan", operator_reference(42), 0),
                          ("Contoh Jya", "contoh jya", "Contoh Jaya", "supplier", operator_reference(42), 0)])
        found = self.memory.recall(ADMIN, FORM)
        self.assertEqual([(item.read_text, item.chosen_text) for item in found],
                         [("Contoh Jya", "Contoh Jaya"), ("batlle ef", "Battle EF 2")])
        self.memory.used(ADMIN, found)
        self.assertEqual(self.query("SELECT use_count, last_used_at IS NOT NULL FROM choice_memories"),
                         [(1, True), (1, True)])
        (listed,) = self.memory.handle(ADMIN, "ingatan")
        self.assertIn("\"Contoh Jya\" → \"Contoh Jaya\" · supplier", listed.text)
        self.assertIn("dipakai 1x", listed.text)
        self.assertIn("Hanya Owner", self.memory.handle(ADMIN, "lupa Contoh Jya")[0].text)
        self.assertIn("✅ Dilupakan", self.memory.handle(OWNER, "lupa Contoh Jya")[0].text)
        self.assertEqual(self.query("SELECT kind FROM choice_memories"), [("ejaan",)])

    def test_menu_buttons_change_and_forget(self):
        self.teach("ingat supplier Contoh Jya = Contoh Jaya")
        (pick,) = self.memory.handle(OWNER, "ubah ingatan")
        _, command = self.memory.press(OWNER, pick.buttons[0][0][1])
        self.assertIn("✅ Diingat", self.teach(command.text.replace("= Contoh Jaya", "= Contoh Jaya Baru")))
        self.assertEqual(self.query("SELECT chosen_text FROM choice_memories"), [("Contoh Jaya Baru",)])
        (pick,) = self.memory.handle(OWNER, "hapus ingatan")
        (ask,) = self.memory.press(OWNER, pick.buttons[0][0][1])
        self.assertIn("✅ Dilupakan", self.memory.press(OWNER, ask.buttons[0][1])[0].text)
        self.assertEqual(self.query("SELECT count(*) FROM choice_memories"), [(0,)])

    def test_the_database_refuses_numbers_and_the_role_cannot_rewrite(self):
        self.teach("ingat Batlle EF = Battle EF")
        with self.assertRaises(psycopg.errors.CheckViolation), psycopg.connect(self.dsn) as connection:
            connection.execute("INSERT INTO choice_memories (read_text, read_key, chosen_text, kind, created_at, "
                               "created_by_actor_reference) VALUES ('Uji', 'uji', '1.500.000', 'ejaan', now(), 'x')")
        with self.assertRaises(psycopg.errors.CheckViolation), psycopg.connect(self.dsn) as connection:
            connection.execute("INSERT INTO choice_memories (read_text, read_key, chosen_text, kind, created_at, "
                               "created_by_actor_reference) VALUES ('0812 3456 7', 'x', 'Uji', 'ejaan', now(), 'x')")
        with self.assertRaises(psycopg.errors.InsufficientPrivilege), psycopg.connect(self.dsn) as connection:
            connection.execute("UPDATE choice_memories SET chosen_text = 'Lain'")
        with self.assertRaises(psycopg.errors.InsufficientPrivilege), psycopg.connect(self.dsn) as connection:
            connection.execute("TRUNCATE choice_memories")
        with self.admin() as connection:
            connection.execute(sql.SQL("GRANT UPDATE (chosen_text) ON choice_memories TO {}").format(
                sql.Identifier(self.role)))
        with self.assertRaises(PermissionError):
            self.memory.handle(OWNER, "ingatan")
        with self.admin() as connection:
            connection.execute(sql.SQL("REVOKE UPDATE (chosen_text) ON choice_memories FROM {}").format(
                sql.Identifier(self.role)))
            connection.execute(sql.SQL("GRANT TRUNCATE ON choice_memories TO {}").format(sql.Identifier(self.role)))
        with self.assertRaises(PermissionError):
            self.memory.recall(OWNER, FORM)

    def test_the_down_migration_removes_the_table(self):
        self.teach("ingat Batlle EF = Battle EF")
        with self.admin() as connection:
            connection.execute(DOWN)
        self.assertEqual(self.query("SELECT to_regclass('choice_memories')"), [(None,)])
        self.assertEqual([reply.text for reply in self.memory.handle(OWNER, "ingatan")], [NOT_READY])
        self.assertEqual(self.memory.recall(OWNER, FORM), [])


if __name__ == "__main__":
    unittest.main()
