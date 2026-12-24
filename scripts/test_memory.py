"""Run: python scripts/test_memory.py"""
import contextlib
import io
import tempfile
import unittest
from pathlib import Path

import memory


class MemoryTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.addCleanup(setattr, memory, "ROOT", memory.ROOT)
        memory.ROOT = Path(self.tmp.name)

    def m(self, *args, code=0):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            got = memory.main([str(a) for a in args])
        self.assertEqual(got, code, out.getvalue())
        return out.getvalue()

    def fact(self, text, *more):
        return self.m("add", "fact", text, "--by", "uncle-tat", *more)

    def test_recall_english_word_forms_and_ranking(self):
        self.fact("Contract renewals happen every March")
        self.fact("The office is in Shenzhen")
        out = self.m("recall", "renewal contracts")
        self.assertIn("March", out)
        self.assertNotIn("Shenzhen", out)
        self.assertIn("nothing found", self.m("recall", "giraffe"))

    def test_recall_chinese(self):
        self.fact("客户喜欢简短的市场分析报告")
        self.fact("办公室在深圳")
        out = self.m("recall", "市场")
        self.assertIn("报告", out)
        self.assertNotIn("深圳", out)

    def test_filters(self):
        self.fact("alpha pricing", "--project", "p1")
        self.m("add", "note", "beta pricing", "--by", "sing")
        self.assertNotIn("alpha", self.m("recall", "pricing", "--by", "sing"))
        self.assertNotIn("beta", self.m("recall", "pricing", "--project", "p1"))

    def test_required_structure(self):
        self.m("add", "lesson", "x", "--by", "sing", code=2)
        self.m("add", "decision", "x", "--by", "sing", code=2)
        self.m("add", "fact", "x", "--by", "sing", "--confidence", "low", code=2)
        self.m("add", "todo", "x", "--by", "sing", "--due", "tomorrow", code=2)
        self.m("add", "fact", "  ", "--by", "sing", code=2)
        self.m("add", "fact", "x", "--by", "Bad Slug", code=2)

    def test_duplicate_warning(self):
        self.fact("Client prefers short weekly reports")
        self.assertIn("similar to #1", self.fact("Client prefers short weekly reports now"))
        self.assertIn("#1 and #2", self.m("scan"))

    def test_links_edit_and_doctor(self):
        self.fact("Budget is fixed")
        self.fact("Vendor list lives on the wiki")
        self.m("link", 1, 2)
        self.assertIn("linked to #1", self.m("recall", "budget"))
        self.assertIn("flexible", self.m("edit", 1, "--text", "Budget is flexible"))
        self.m("link", 1, 9, code=2)
        self.assertIn("integrity: ok; broken links: 0", self.m("doctor"))

    def test_forget_restore_erase(self):
        self.fact("Secret handshake zebra")
        self.m("forget", 1)
        self.assertIn("nothing found", self.m("recall", "zebra"))
        self.m("restore", 1)
        self.assertIn("zebra", self.m("recall", "zebra"))
        self.m("edit", 1, "--text", "Secret zebra v2")
        self.m("forget", 1, "--erase")
        self.m("restore", 1, code=2)
        self.assertNotIn(b"zebra", (memory.ROOT / "memory/team.db").read_bytes())

    def test_merge_keeps_evidence_and_weakest_confidence(self):
        self.fact("Mondays are slow", "--confidence", "high", "--tags", "sales")
        self.fact("Tuesdays are slow", "--confidence", "low", "--verify", "check tills", "--tags", "sales")
        self.m("merge", 1, 2, "--text", "Early week is quiet", "--by", "uncle-tat")
        out = self.m("recall", "sales")
        self.assertTrue(out.startswith("#3 [insight, low]"), out)
        self.assertIn("#1", out)
        self.m("merge", 1, 2, "--text", "again", "--by", "uncle-tat", code=2)

    def test_brief(self):
        self.assertIn("memory is empty", self.m("brief"))
        self.m("add", "profile", "Client writes in Chinese and English", "--by", "front-desk")
        self.m("add", "todo", "Call back", "--by", "front-desk", "--due", "2020-01-01")
        self.fact("Stores close at nine")
        out = self.m("brief", "--query", "stores")
        for part in ("CLIENT PROFILE", "DUE", "RELEVANT"):
            self.assertIn(part, out)
        self.m("done", 2)
        self.assertNotIn("Call back", self.m("brief"))

    def age(self, days):
        """Pretend every link was last used that many days ago."""
        with contextlib.closing(memory.connect()) as db, db:
            db.execute("UPDATE link SET used=date('now','localtime',?)", (f"-{days} days",))

    def test_use_makes_links_that_fade(self):
        self.fact("Budget is fixed", "--tags", "money")
        self.fact("Payroll runs on Friday", "--tags", "money")
        self.m("recall", "money")
        self.m("recall", "money")
        self.assertNotIn("linked", self.m("recall", "budget", "--no-reinforce"))  # once, on one day, proves nothing
        self.age(1)
        self.m("recall", "money")
        self.assertIn("linked to #1", self.m("recall", "budget", "--no-reinforce"))
        self.age(60)
        self.assertNotIn("linked", self.m("recall", "budget", "--no-reinforce"))
        self.m("link", 1, 2)
        self.age(900)
        self.assertIn("linked to #1", self.m("recall", "budget", "--no-reinforce"))
        self.m("unlink", 1, 2)
        self.m("unlink", 1, 2, code=2)
        self.assertNotIn("linked", self.m("recall", "budget", "--no-reinforce"))

    def test_relevance_beats_recency_and_kind(self):
        self.fact("Glaucoma drops lower eye pressure", "--tags", "glaucoma")
        for n in range(6):
            self.m("add", "lesson", f"Report {n} mentioned the eye", "--by", "sing", "--outcome", "o", "--limits", "l", "--confidence", "high")
        self.assertTrue(self.m("recall", "glaucoma eye pressure").startswith("#1 "))

    def test_search_without_fts5(self):
        self.fact("Contract renewals happen every March")
        self.fact("客户喜欢简短的市场分析报告")
        real = memory.sqlite3.connect
        self.addCleanup(setattr, memory.sqlite3, "connect", real)

        def connect(name, *a, **k):
            if name == ":memory:":
                raise memory.sqlite3.OperationalError("no such module: fts5")
            return real(name, *a, **k)

        memory.sqlite3.connect = connect
        self.assertIn("March", self.m("recall", "renewal"))
        self.assertIn("报告", self.m("recall", "市场"))

    def test_query_syntax_is_harmless(self):
        self.fact("alpha")
        for query in ('"', "NEAR(", "a AND OR *", "tags:x", "-", ""):
            self.m("recall", query)

    def test_check_warns_and_saves_nothing(self):
        self.fact("Client budget is 5000 dollars", "--confidence", "high")
        self.assertIn("same subject as #1", self.m("check", "decision", "Client budget is 9000 dollars total"))
        self.assertIn("nothing like it", self.m("check", "fact", "Whales sing"))
        self.assertIn("active memories: 1", self.m("doctor"))

    def test_scan_proposes_groups_used_together(self):
        for text in ("Ink costs rise", "Paper costs rise again", "Toner is scarce"):
            self.fact(text)
        self.m("link", 1, 2)
        self.assertNotIn("USED TOGETHER", self.m("scan"))
        self.m("link", 2, 3)
        self.assertIn("USED TOGETHER", self.m("scan"))

    def test_history_says_who(self):
        self.fact("Old text")
        self.m("edit", 1, "--text", "New text", "--by", "front-desk")
        self.assertIn("edit by front-desk: text was: Old text", self.m("history", 1))

    def test_an_old_store_is_upgraded_with_its_links(self):
        folder = memory.ROOT / "memory"
        folder.mkdir()
        with contextlib.closing(memory.sqlite3.connect(folder / "team.db")) as db, db:
            db.executescript(memory.SCHEMA)
            for text in ("Budget is fixed", "Vendor list lives on the wiki"):
                db.execute("INSERT INTO memory (kind, by, text, confidence, created, last_used)"
                           " VALUES ('fact','sing',?,'medium','2025-01-01','2025-01-01')", (text,))
            db.execute("INSERT INTO link VALUES (1,2)")
        self.assertIn("linked to #1", self.m("recall", "budget"))
        self.m("edit", 1, "--people", "Ana")
        self.assertIn("Budget", self.m("recall", "ana"))


if __name__ == "__main__":
    unittest.main()
