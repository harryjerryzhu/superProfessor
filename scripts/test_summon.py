"""Run: python scripts/test_summon.py"""
import contextlib
import io
import shutil
import tempfile
import unittest
from pathlib import Path

import memory
import summon
import team

REPO = Path(__file__).resolve().parent.parent


class SummonTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        for module in (team, memory):
            self.addCleanup(setattr, module, "ROOT", module.ROOT)
            module.ROOT = Path(self.tmp.name)
        shutil.copytree(REPO / "mentors", team.ROOT / "mentors")
        shutil.copytree(REPO / ".claude", team.ROOT / ".claude")

    def call(self, main, *args, code=0):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            got = main(list(args))
        self.assertEqual(got, code, out.getvalue())
        return out.getvalue()

    def test_matching(self):
        self.assertIn("Third Brother", self.call(summon.main, "please analyse this data"))
        self.assertIn("Third Brother", self.call(summon.main, "帮我做数据分析"))
        self.assertIn("exact name", self.call(summon.main, "sing"))
        self.call(summon.main, "make slides and write a report", code=4)
        self.assertIn("Nobody", self.call(summon.main, "underwater basket weaving", code=3))

    def test_near_miss_is_not_summoned(self):
        out = self.call(summon.main, "write a poem", code=3)
        self.assertIn("word(s) in common", out)
        self.assertNotIn("# Summoned", out)

    def test_package_has_memory_files_and_context(self):
        self.call(memory.main, "add", "fact", "Sales data excludes returns", "--by", "uncle-tat")
        self.call(team.main, "new", "x")
        folder = self.call(team.main, "add-task", "x", "third-brother", "t").strip()
        out = self.call(summon.main, "third-brother", "--query", "sales", "--task", folder)
        self.assertIn("excludes returns", out)
        self.assertIn("SKILL.md", out.split("## Files this profile cites")[1])
        self.assertIn("excludes returns", (Path(folder) / "context.md").read_text(encoding="utf-8"))
        self.call(summon.main, "third-brother", "--task", self.tmp.name, code=2)

    def test_requests_to_write_a_review_do_not_summon_the_reviewer(self):
        for request in ("write a review manuscript about glaucoma", "draft a literature review report on lithium",
                        "write a peer-reviewed article", "review report of Q3 sales"):
            hits, _ = summon.find(request)
            self.assertNotIn("bao-longxing", [p[1].stem for p, _ in hits], request)
        for request in ("please review my manuscript", "I want an independent review", "请帮我审稿"):
            self.assertIn("bao-longxing", self.call(summon.main, request))

    def test_reviewer_gets_no_team_memory_for_a_final_check(self):
        self.call(memory.main, "add", "note", "Mentor thinks section 8 is fine", "--by", "uncle-tat")
        self.assertNotIn("section 8", self.call(summon.main, "bao-longxing", "--query", "section"))
        final = team.ROOT / "final"
        final.mkdir()
        (final / "review.md").write_text("x", encoding="utf-8")
        self.call(summon.main, "bao-longxing", "--task", str(final), code=2)

    def test_broken_profile_is_reported_not_dropped(self):
        path = team.ROOT / ".claude/agents/sing.md"
        path.write_text(path.read_text(encoding="utf-8").replace("\ntriggers:", "\ntrigger:", 1), encoding="utf-8")
        self.assertIn("'sing' cannot be summoned", self.call(summon.main, "sing", code=3))

    def test_index_lists_everyone(self):
        self.call(team.main, "roster")
        index = (team.ROOT / "TEAM_INDEX.md").read_text(encoding="utf-8")
        for _, path, _ in summon.people():
            self.assertIn(path.stem, index)


if __name__ == "__main__":
    unittest.main()
