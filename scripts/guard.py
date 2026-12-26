#!/usr/bin/env python3
"""Checks a tool call before Claude Code runs it. Started by the hook in .claude/settings.json.

  guard.py --install      add that hook to this copy; other settings in the file are kept

Updates and packages never carry settings.json, because it can run commands. Each copy installs its own.

It refuses:
  - editing by hand what only the scripts may write: the memory store, the audit trail, the index,
    the lists of reviewed files, and any 'approved' or 'status' field
  - a review or a stage check written by anyone but a reviewer
  - changing work that is with the reviewer, signed off or closed
  - a task's output written by the mentor, by someone else's member, or while the task is not in progress
  - a new profile that did not start from its template
  - subagents recording steps or approvals; team members writing to memory; reviewers reading it
  - an approval whose --said quotes words the client has not typed in this conversation

It is a guard rail, not a lock. File edits are checked exactly; shell commands only for the obvious cases.
If it fails, the call goes ahead. To switch it off, set TEAM_GUARD=off before starting Claude Code.
"""
import json
import os
import re
import sys
from pathlib import Path

import team

SCRIPTS_ONLY = re.compile(r"memory/(team\.db|audit\.jsonl|approvals\.log)|TEAM_INDEX\.md|core-files\.json"
                          r"|projects/[^/]+/(final/under-review|checks/S\d+)\.txt", re.I)
PROFILE = re.compile(r"(mentors|\.claude/agents)/([^/]+)\.md", re.I)
REVIEW = re.compile(r"projects/([^/]+)/(checks/S\d+|final/review(-\w+)?)\.md", re.I)
FINAL = re.compile(r"projects/([^/]+)/final/.+", re.I)
WORK = re.compile(r"projects/([^/]+)/tasks/([^/]+)/(output/.+|report\.md)", re.I)
RECORD = re.compile(r"projects/[^/]+/(brief|plan|tasks/[^/]+/task)\.md", re.I)
SHELL_WRITE = re.compile(
    r"(>>?|\b(?:Out-File|Set-Content|Add-Content|Clear-Content|Remove-Item|tee|rm|mv|truncate)\b|\bsed\s+(?:-\w+\s+)*-i)"
    r"[^|;&\n]*(team\.db|audit\.jsonl|approvals\.log|TEAM_INDEX\.md|core-files\.json|under-review\.txt)", re.I)
STEP = re.compile(r"\bteam\.py[\"']?\s+(approve|new|add-task|stage|set|draft|learn|debate|decide)\b")
SAID = re.compile(r"\bteam\.py[\"']?\s+(?:approve|stage|set|decide)\b[^\n]*?--said[= ]+(\"(?:[^\"\\`]|\\.|`.)*\"|'(?:[^']|'')*'|\S+)")
MEMORY = re.compile(r"\bmemory\.py[\"']?\s+(\w+)")
MEMORY_LOOK = {"recall", "brief", "export", "history", "scan", "check", "doctor"}
NOT_THE_CLIENT = ("<task-notification", "<system-reminder", "<local-command", "<side-sessions", "<ci-monitor",
                  "Another Claude session", "This session is being continued", "Base directory for this skill")


def deny(why):
    return "deny", why


def role(event):
    """(slug, kind) of who is calling: kind is lead for the main conversation, else reviewer, member or other."""
    if not event.get("agent_id"):
        return "", "lead"
    slug = event.get("agent_type") or ""
    path = team.ROOT / ".claude/agents" / f"{slug}.md"
    return slug, team.kind_of(path) if re.fullmatch(r"[a-z0-9-]+", slug) and path.is_file() else "other"


def after(path, tool, given):
    """The file's text once this call has run, or None if that cannot be told."""
    if tool == "Write":
        return given.get("content", "")
    if not path.is_file():
        return None
    text = team.read(path).replace("\r\n", "\n")
    for e in given.get("edits") or [given]:
        old, new = e.get("old_string", ""), e.get("new_string", "")
        text = text.replace(old, new) if e.get("replace_all") else text.replace(old, new, 1)
    return text


def field(text, key):
    head = re.match(r"---\r?\n(.*?)\r?\n---", (text or "").lstrip("\ufeff"), re.S)
    found = re.search(rf"(?m)^{key}:[ \t]*(.*?)[ \t]*\r?$", head[1]) if head else None
    return found[1] if found else ""


def check_file(event, target):
    path = Path(target)
    path = (path if path.is_absolute() else Path(event.get("cwd") or ".") / path).resolve()
    if not path.is_relative_to(team.ROOT.resolve()):
        return None
    name = path.relative_to(team.ROOT.resolve()).as_posix()
    slug, kind = role(event)
    if SCRIPTS_ONLY.fullmatch(name):
        return deny(f"{name} is written by the scripts only. Use team.py or memory.py.")
    if PROFILE.fullmatch(name) and not path.exists():
        return deny('Start a new profile from a role template. See them with: python scripts/team.py templates. '
                    'Then: python scripts/team.py draft mentor|reviewer|member <slug> --name "<name>" --template <template>')
    if PROFILE.fullmatch(name) or RECORD.fullmatch(name):
        now, then = after(path, event["tool_name"], event["tool_input"]), team.read(path) if path.is_file() else ""
        if now is not None:
            if field(now, "approved") == "yes" != field(then, "approved"):
                return deny("Only the client approves. Record their words with team.py approve ... --said.")
            if then and field(now, "status") != field(then, "status"):
                return deny("Change a status with team.py set, which checks that the step is allowed.")
    if m := REVIEW.fullmatch(name):
        project = team.ROOT / "projects" / m[1]
        if kind in ("lead", "member"):
            return deny(f"{name} belongs to the reviewer. Answer findings in checks/<id>-answer.md or final/response.md.")
        if kind == "reviewer" and slug not in team.reviewers(project):
            return deny(f"{slug} is not a reviewer of this project.")
        return None
    if m := FINAL.fullmatch(name):
        project = team.ROOT / "projects" / m[1]
        if (project / "brief.md").is_file():
            team.must_be_working(project)  # says what to do first
    if m := WORK.fullmatch(name):
        project = team.ROOT / "projects" / m[1]
        task = project / "tasks" / m[2] / "task.md"
        if not task.is_file():
            return None
        team.must_be_working(project)
        t = team.meta(task)
        if kind == "lead":
            return deny(f"{t['id']} is {t['member']}'s work. Send them what has to change; a lead who fixes it cannot also judge it.")
        if kind != "other" and slug != t["member"]:
            return deny(f"{t['id']} belongs to {t['member']}, not {slug}.")
        if t["status"] not in ("assigned", "revise"):
            return deny(f"{t['id']} is '{t['status']}', so its files stay as they are. The mentor can set it to revise.")
    return None


def client_words(transcript):
    """What the client typed or chose in this conversation. None if the record cannot be read."""
    if not transcript or not os.path.isfile(transcript):
        return None
    out = []
    with open(transcript, encoding="utf-8", errors="replace") as f:
        for line in f:
            try:
                e = json.loads(line)
            except ValueError:
                continue
            if not isinstance(e, dict) or e.get("isMeta") or e.get("isSidechain") or e.get("isCompactSummary"):
                continue
            texts, extra = [], e.get("attachment")
            if e.get("type") == "attachment" and isinstance(extra, dict) and extra.get("type") == "queued_command":
                if extra.get("commandMode", "prompt") == "prompt" and not extra.get("isMeta"):
                    e, texts = {**e, "origin": extra.get("origin") or e.get("origin")}, [extra.get("prompt")]
            elif e.get("type") == "user" and isinstance(e.get("message"), dict):
                content = e["message"].get("content")
                texts = [content] if isinstance(content, str) else [
                    b.get("text") for b in content or [] if isinstance(b, dict) and b.get("type") == "text"]
                result = e.get("toolUseResult")
                answers = result.get("answers") if isinstance(result, dict) and "questions" in result else None
                if isinstance(answers, dict):
                    out += [str(v) for v in answers.values()]
            origin = e.get("origin")
            if isinstance(origin, dict) and origin.get("kind", "human") != "human":
                continue
            for t in texts:
                if not isinstance(t, str):
                    continue
                if t.lstrip().startswith("<command-"):
                    t = "\n".join(re.findall(r"<command-args>(.*?)</command-args>", t, re.S))
                if not t.lstrip().startswith(NOT_THE_CLIENT):
                    out.append(t)
    return out


def plain(text):
    text = text.translate(str.maketrans("“”‘’", "\"\"''")).casefold()
    return " ".join(text.split()).strip(" .!。！\"'")


def typed(quote, words):
    quote = plain(quote)
    edge = "[a-z0-9]"
    return bool(quote) and any(re.search(rf"(?<!{edge}){re.escape(quote)}(?!{edge})", plain(w)) for w in words)


def check_shell(event, command):
    slug, kind = role(event)
    if m := SHELL_WRITE.search(command):
        return deny(f"{m[2]} is written by the scripts only. Use team.py or memory.py.")
    if kind in ("reviewer", "member"):
        if m := STEP.search(command):
            return deny(f"The mentor records steps ('{m[1]}'). Put this in your report.")
        for m in MEMORY.finditer(command):
            if kind == "reviewer":
                return deny("A reviewer starts cold and does not use the team's memory.")
            if m[1] not in MEMORY_LOOK:
                return deny("Members do not write to memory. Suggest it in your report.")
    quotes = [q[1:-1] if q[0] in "\"'" else q for q in SAID.findall(command)]
    quotes = [q.replace("''", "'").replace('\\"', '"').replace('`"', '"') for q in quotes]
    if quotes:
        if kind != "lead":
            return deny("Only the main conversation talks to the client, so only it can record their words.")
        words = client_words(event.get("transcript_path"))
        for q in quotes if words is not None else ():
            if not typed(q, words):
                return deny(f'the client has not typed "{q}" in this conversation. Ask them, and quote their reply exactly. '
                            "If they typed it a moment ago, try once more: the record can lag.")
    return None


def judge(event):
    """None to stay out of the way, or ("deny", why)."""
    given, tool = event.get("tool_input") or {}, event.get("tool_name")
    try:
        if tool in ("Bash", "PowerShell"):
            return check_shell(event, given.get("command") or "")
        if target := given.get("file_path") or given.get("notebook_path"):
            return check_file(event, target)
    except team.TeamError as e:
        return deny(str(e))
    return None


HOOK = {"matcher": "Edit|Write|MultiEdit|NotebookEdit|Bash|PowerShell",
        "hooks": [{"type": "command", "command": "python", "args": ["${CLAUDE_PROJECT_DIR}/scripts/guard.py"], "timeout": 20}]}


def install():
    path = team.ROOT / ".claude/settings.json"
    try:
        settings = json.loads(team.read(path)) if path.is_file() else {}
        before = settings.setdefault("hooks", {}).setdefault("PreToolUse", [])
        if "scripts/guard.py" in json.dumps(before):
            print("the guard is already installed")
            return 0
        before.append(HOOK)
    except (ValueError, AttributeError):
        print(f"error: {path} is not valid; nothing was changed", file=sys.stderr)
        return 2
    path.parent.mkdir(exist_ok=True)
    team.write(path, json.dumps(settings, indent=2, ensure_ascii=False) + "\n")
    print(f"installed in {path}; if it does not take effect at once, start a new session")
    return 0


def main():
    if sys.argv[1:] == ["--install"]:
        return install()
    if os.environ.get("TEAM_GUARD", "").lower() == "off":
        return 0
    try:
        found = judge(json.loads(sys.stdin.buffer.read().decode("utf-8-sig")))
    except Exception as e:  # a fault here must never stop the work
        print(f"guard.py: {type(e).__name__}: {e}", file=sys.stderr)
        return 0
    if found:
        print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": found[0],
                                                 "permissionDecisionReason": "superProfessor: " + found[1]}}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
