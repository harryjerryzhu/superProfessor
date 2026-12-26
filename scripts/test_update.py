"""Run: python scripts/test_update.py"""
import contextlib
import io
import json
import shutil
import tempfile
import unittest
import zipfile
from pathlib import Path

import team
import update

REPO = Path(__file__).resolve().parent.parent


class UpdateTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.addCleanup(setattr, team, "ROOT", team.ROOT)
        base = Path(self.tmp.name)
        self.mine, self.source = base / "mine", base / "source"
        for root in (self.mine, self.source):
            shutil.copytree(REPO, root, ignore=shutil.ignore_patterns(
                "projects", "memory", ".git", ".backup", "__pycache__", "update-source.txt", "*.new"))
            self.stamp(root, "1.0.0")
        team.ROOT = self.mine

    def stamp(self, root, version):
        team.ROOT = root
        self.run_cmd("--stamp", version)
        team.ROOT = self.mine

    def run_cmd(self, *args, code=0):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            got = update.main(list(args))
        self.assertEqual(got, code, out.getvalue())
        return out.getvalue()

    def edit(self, root, name, text):
        with open(root / name, "a", encoding="utf-8", newline="\n") as f:
            f.write(text)

    def read(self, name):
        return (self.mine / name).read_text(encoding="utf-8")

    def test_update_keeps_client_data_and_edits(self):
        self.edit(self.source, "README.md", "\nnew readme\n")
        self.edit(self.source, "CLAUDE.md", "\nnew claude\n")
        sing = self.source / ".claude/agents/sing.md"
        sing.write_text(sing.read_text(encoding="utf-8").replace("## Domain", "## Domain\nnew scope", 1), encoding="utf-8")
        self.stamp(self.source, "1.1.0")
        self.edit(self.mine, ".claude/agents/sing.md", "- my lesson\n")
        self.edit(self.mine, "CLAUDE.md", "\nmy edit\n")
        team.set_meta(self.mine / ".claude/agents/sing.md", "approved", "yes")
        team.set_meta(self.mine / ".claude/agents/third-brother.md", "approved", "yes")
        (self.mine / "projects").mkdir()
        (self.mine / "projects/x.txt").write_text("client", encoding="utf-8")
        shutil.copy(self.mine / "mentors/uncle-tat.md", self.mine / "mentors/custom.md")

        self.assertIn("Nothing was changed", self.run_cmd("--from", str(self.source)))
        self.assertNotIn("new readme", self.read("README.md"))
        self.run_cmd("--from", str(self.source), "--apply")
        self.assertIn("new readme", self.read("README.md"))
        self.assertIn("new scope", self.read(".claude/agents/sing.md"))
        self.assertIn("- my lesson", self.read(".claude/agents/sing.md"))
        self.assertIn("my edit", self.read("CLAUDE.md"))
        self.assertIn("new claude", self.read("CLAUDE.md.new"))
        self.assertEqual(team.meta(self.mine / ".claude/agents/sing.md")["approved"], "no")
        self.assertEqual(team.meta(self.mine / ".claude/agents/third-brother.md")["approved"], "yes")
        self.assertEqual(self.read("projects/x.txt"), "client")
        self.assertTrue((self.mine / "mentors/custom.md").is_file())
        backups = list((self.mine / ".backup").glob("*/README.md"))
        self.assertEqual(len(backups), 1)
        self.assertNotIn("new readme", backups[0].read_text(encoding="utf-8"))
        self.assertIn("no file changes", self.run_cmd())  # source remembered

    def test_a_replaced_template_is_exactly_the_new_one(self):
        name = "role_template/engineer-template.md"
        path = self.source / name
        path.write_text(path.read_text(encoding="utf-8").replace("## Domain", "## Domain\nnew scope", 1), encoding="utf-8")
        self.stamp(self.source, "1.1.0")
        self.run_cmd("--from", str(self.source), "--apply")
        self.assertEqual(self.read(name), path.read_text(encoding="utf-8"))
        self.assertIn("as installed", self.run_cmd("--local"))

    def test_hostile_source_is_refused(self):
        for bad in ("../evil.py", ".claude/settings.json", "projects/x.md", "C:/x.py", "scripts/a/../../x.py"):
            (self.source / update.MANIFEST).write_text(
                json.dumps({"version": "9.0.0", "files": {bad: "0"}}), encoding="utf-8")
            self.assertIn("refusing", self.run_cmd("--from", str(self.source), "--apply", code=2))

    def test_tampered_source_is_refused(self):
        self.edit(self.source, "scripts/team.py", "\n# tampered\n")
        self.assertIn("does not match", self.run_cmd("--from", str(self.source), "--apply", code=2))

    def test_core_patterns(self):
        for name in ("CLAUDE.md", "scripts/a.py", ".claude/skills/mentor/SKILL.md", ".claude/skills/mentor/a/b/c.md",
                     ".claude/skills/role-engineer/SKILL.md", ".claude/skills/role-engineer/references/a.md"):
            self.assertTrue(update.is_core(name), name)
        for name in ("x/CLAUDE.md", "scripts/a/b.py", ".claude/skills/other/SKILL.md", "scripts/a.pyx", "CLAUDExmd"):
            self.assertFalse(update.is_core(name), name)

    def test_bad_sources(self):
        self.assertIn("no update source", self.run_cmd(code=2))
        self.run_cmd("--from", "file:///x", code=2)
        self.run_cmd("--from=--upload-pack=x", code=2)

    def test_package_has_no_client_data_and_is_a_valid_source(self):
        self.edit(self.mine, ".claude/agents/sing.md", "- client Acme hates tabs\n")
        (self.mine / "memory").mkdir()
        (self.mine / "memory/team.db").write_bytes(b"private")
        target = Path(self.tmp.name) / "share.zip"
        self.run_cmd("--package", str(target))
        with zipfile.ZipFile(target) as z:
            self.assertFalse([n for n in z.namelist() if n.endswith(".db")])
            self.assertNotIn(b"Acme", z.read("superProfessor/.claude/agents/sing.md"))
            z.extractall(Path(self.tmp.name) / "unzipped")
        self.run_cmd("--from", str(Path(self.tmp.name) / "unzipped/superProfessor"))


if __name__ == "__main__":
    unittest.main()
