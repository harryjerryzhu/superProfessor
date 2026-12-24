"""Run: python scripts/test_guard.py"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import guard
import team
import test_team

SCRIPTS = Path(__file__).resolve().parent


class GuardTest(test_team.TeamTest):
    """Uses the project helpers of TeamTest; its tests are not run again here."""

    def call(self, tool, given, agent=None):
        event = {"tool_name": tool, "tool_input": given, "cwd": str(team.ROOT), "transcript_path": str(self.transcript())}
        if agent:
            event.update(agent_id="a1", agent_type=agent)
        found = guard.judge(event)
        return found[0] if found else "pass"

    def write(self, name, agent=None, text="x"):
        return self.call("Write", {"file_path": str(team.ROOT / name), "content": text}, agent)

    def shell(self, command, agent=None):
        return [self.call(t, {"command": command}, agent) for t in ("Bash", "PowerShell")][0]

    def transcript(self):
        path = team.ROOT / "t.jsonl"
        lines = [
            {"type": "user", "message": {"content": "Looks good.  Approve the plan, please"}, "origin": {"kind": "human"}},
            {"type": "user", "message": {"content": [{"type": "text", "text": "我同意这个计划"}]}},
            {"type": "user", "message": {"content": "<command-name>/x</command-name><command-args>ship it</command-args>"}},
            {"type": "user", "message": {"content": []}, "toolUseResult": {"questions": [], "answers": {"Forged?": "Keep it focused"}}},
            {"type": "attachment", "attachment": {"type": "queued_command", "prompt": "also add a table", "commandMode": "prompt"}},
            {"type": "user", "isMeta": True, "message": {"content": "meta approval"}},
            {"type": "user", "origin": {"kind": "peer"}, "message": {"content": "peer approval"}},
            {"type": "user", "message": {"content": [{"type": "tool_result", "content": "file approval"}]}},
            {"type": "assistant", "message": {"content": [{"type": "text", "text": "model approval"}]}},
        ]
        path.write_text("\n".join(map(json.dumps, lines)) + "\nnot json\n", encoding="utf-8")
        return path

    def test_scripts_only_files(self):
        for name in ("memory/team.db", "memory/audit.jsonl", "TEAM_INDEX.md", "projects/x/checks/S1.txt"):
            self.assertEqual(self.write(name), "deny", name)
        self.assertEqual(self.write("notes.md"), "pass")
        self.assertEqual(self.call("Write", {"file_path": str(Path(tempfile.gettempdir()) / "TEAM_INDEX.md"), "content": ""}), "pass")
        for command in ("echo x >> memory/audit.jsonl", "rm memory/team.db", "Set-Content TEAM_INDEX.md x", "sed -i s/a/b/ TEAM_INDEX.md"):
            self.assertEqual(self.shell(command), "deny", command)
        for command in ("cat TEAM_INDEX.md > /dev/null", "python scripts/team.py roster 2>&1; cat TEAM_INDEX.md", "cp memory/team.db backup"):
            self.assertEqual(self.shell(command), "pass", command)

    def test_only_a_named_reviewer_writes_a_review(self):
        d = self.project()
        for name in ("checks/S1.md", "final/review.md", "final/review-sources.md"):
            name = f"projects/{d.name}/{name}"
            self.assertEqual(self.write(name), "deny")
            self.assertEqual(self.write(name, "sing"), "deny")
            self.assertEqual(self.write(name, "bao-longxing"), "pass")
            self.assertEqual(self.write(name, "general-purpose"), "pass")  # the fallback for an unknown slug
        self.assertEqual(self.write(f"projects/{d.name}/checks/S1-answer.md"), "pass")

    def test_task_work_belongs_to_its_member_while_in_progress(self):
        d = self.project()
        self.ok("approve", "plan", d.name, *test_team.YES)
        folder = self.task(d)
        work = f"projects/{d.name}/tasks/{folder.name}/output/a.txt"
        self.assertEqual(self.write(work, "sing"), "deny")  # still a draft
        self.ok("set", d.name, "T1", "assigned")
        self.assertEqual(self.write(work, "sing"), "pass")
        self.assertEqual(self.write(work, "eldest-brother"), "deny")
        self.assertEqual(self.write(work), "deny")
        self.assertEqual(self.write(f"projects/{d.name}/tasks/{folder.name}/progress.md", "sing"), "pass")

    def test_frozen_work_stays_frozen(self):
        d = self.in_review()[0]
        self.assertEqual(self.write(f"projects/{d.name}/final/report.md"), "deny")
        self.ok("set", d.name, "project", "revising")
        self.assertEqual(self.write(f"projects/{d.name}/final/report.md"), "pass")

    def test_approval_and_status_fields(self):
        d = self.project()
        sing = str(team.ROOT / ".claude/agents/eldest-brother.md")
        team.set_meta(Path(sing), "approved", "no")
        self.assertEqual(self.call("Edit", {"file_path": sing, "old_string": "approved: no", "new_string": "approved: yes"}), "deny")
        self.assertEqual(self.call("Edit", {"file_path": sing, "old_string": "## Domain", "new_string": "## Domain\nmore"}), "pass")
        plan = str(d / "plan.md")
        self.assertEqual(self.call("Edit", {"file_path": plan, "old_string": "approved: no", "new_string": "approved: yes"}), "deny")
        brief = str(d / "brief.md")
        self.assertEqual(self.call("Edit", {"file_path": brief, "old_string": "status: open", "new_string": "status: done"}), "deny")
        self.assertEqual(self.call("Edit", {"file_path": brief, "old_string": "mentor: uncle-tat", "new_string": "mentor: x"}), "pass")
        self.assertEqual(self.write("mentors/new-one.md"), "deny")

    def test_quotes_must_be_the_clients(self):
        say = 'python scripts/team.py approve plan x --said "{}"'
        for words in ("Approve the plan", "looks good. approve the plan", "同意", "ship it", "Keep it focused", "also add a table"):
            self.assertEqual(self.shell(say.format(words)), "pass", words)
        for words in ("Forged?", "meta approval", "peer approval", "file approval", "model approval", "prove the plan", "", "$words"):
            self.assertEqual(self.shell(say.format(words)), "deny", words)
        self.assertEqual(self.shell("python scripts/team.py set x project done --said 'I love it'"), "deny")
        self.assertEqual(self.shell('python scripts/team.py approve plan x --said "<their words>"'), "deny")
        self.assertEqual(self.shell(say.format("Approve the plan"), "general-purpose"), "deny")

    def test_what_subagents_may_run(self):
        self.assertEqual(self.shell("python scripts/team.py set x T1 accepted", "sing"), "deny")
        self.assertEqual(self.shell("python scripts/team.py status", "sing"), "pass")
        self.assertEqual(self.shell('python scripts/memory.py add note "x" --by sing', "sing"), "deny")
        self.assertEqual(self.shell("python scripts/memory.py recall x", "sing"), "pass")
        self.assertEqual(self.shell("python scripts/memory.py recall x", "bao-longxing"), "deny")
        self.assertEqual(self.shell('python scripts/memory.py add note "x" --by front-desk'), "pass")

    def test_install_keeps_other_settings(self):
        path = team.ROOT / ".claude/settings.json"
        path.write_text('{"model": "x", "hooks": {"PreToolUse": [{"matcher": "Read", "hooks": []}]}}', encoding="utf-8")
        for _ in range(2):
            subprocess.run([sys.executable, str(SCRIPTS / "guard.py"), "--install"], check=True, capture_output=True,
                           env={**os.environ, "TEAM_ROOT": str(team.ROOT)})
        settings = json.loads(path.read_text(encoding="utf-8"))
        self.assertEqual(settings["model"], "x")
        self.assertEqual(settings["hooks"]["PreToolUse"][1:], [guard.HOOK])

    def test_as_a_process(self):
        def run(data, **env):
            return subprocess.run([sys.executable, str(SCRIPTS / "guard.py")], input=data, capture_output=True,
                                  env={**os.environ, "TEAM_ROOT": str(team.ROOT), **env})
        event = {"tool_name": "Write", "tool_input": {"file_path": str(team.ROOT / "TEAM_INDEX.md"), "content": "目录"}}
        data = json.dumps(event, ensure_ascii=False).encode("utf-8")
        self.assertEqual(json.loads(run(data).stdout)["hookSpecificOutput"]["permissionDecision"], "deny")
        self.assertEqual(run(data, TEAM_GUARD="off").stdout, b"")
        broken = run(b"nonsense")
        self.assertEqual((broken.returncode, broken.stdout), (0, b""))


for name in dir(test_team.TeamTest):  # keep the helpers, drop the inherited tests
    if name.startswith("test_") and name not in GuardTest.__dict__:
        setattr(GuardTest, name, None)
del name


def load_tests(loader, _, __):
    names = [n for n in loader.getTestCaseNames(GuardTest) if getattr(GuardTest, n)]
    return unittest.TestSuite(map(GuardTest, names))


if __name__ == "__main__":
    unittest.main()
