#!/usr/bin/env python3
"""Project records and approval gates for the expert team. Standard library only.

  team.py roster                                   list mentors, reviewers and members, report file
                                                   errors, and rebuild TEAM_INDEX.md
  team.py approve mentor|reviewer|member <slug> --said "<client's words>"
  team.py approve plan <project> --said "..."      also fixes the plan, the numbered requests and the reviewers
  team.py new "<title>"                            create a project
  team.py add-task <project> <member> "<title>" --serves R1,R2 [--needs T1,T2]
  team.py stage <project> T1,T2                    open an independent check of accepted tasks, which
                                                   later tasks need before they can start
  team.py stage <project> T1 --said "..."          the client goes ahead without a passing check
  team.py set <project> <task> <status>            assigned, submitted, revise or accepted
  team.py set <project> project <status>           in-review, revising, reviewed or done; in-review first
                                                   compares final/ with its sources (claims.py)
  team.py status [<project>]                       show progress
  team.py check <project>                          what is still in the way of closing?
  team.py templates [mentor|reviewer|member]       the role templates there are; look here first
  team.py new-template mentor|reviewer|member <name> --role "<role>"
                                                   no template fits: start one in role_template/
  team.py draft mentor|reviewer|member <slug> --name "<display name>" --template <name>
                                                   start a new profile from a role template
  team.py learn <slug> works|avoid "<what>" --when "<situation>"
                                                   add a lesson to one person's profile
  team.py debate "<question>" --voices a,b [--project P]
                                                   open the record of a debate between approved people
  team.py decide <debate file> --said "..."        the client's decision, once the record is complete
  team.py audit [--limit N]                        every recorded step, and whether the record is intact

Whatever is the client's to decide needs --said with their own words, which go in the record:
every approval, 'done', and going ahead when a reviewer's verdict is not 'accept'. A task's 'accepted'
is the mentor's judgment. The client approves the finished work once, with 'done', after the review.
Every step is also added to memory/audit.jsonl, where each line seals the one before it. These scripts
cannot tell who typed a verdict or a quote; guard.py, run by Claude Code before each tool call, checks that.
"""
import argparse
import datetime
import hashlib
import json
import os
import re
import sys
from pathlib import Path

import claims

ROOT = Path(os.environ.get("TEAM_ROOT") or Path(__file__).resolve().parent.parent)
NEXT = {  # allowed task status changes
    "draft": {"assigned"},
    "assigned": {"submitted"},
    "submitted": {"revise", "accepted"},
    "revise": {"submitted"},
    "accepted": {"revise"},
}
PROJECT_NEXT = {  # allowed project status changes: the review gate
    "open": {"in-review"},
    "in-review": {"revising", "reviewed"},
    "revising": {"in-review"},
    "reviewed": {"revising", "done"},
    "done": {"revising"},
}
WORKING = ("open", "revising")  # the only states in which the work itself may change
AGENT_KINDS = ("reviewer", "member")  # both live in .claude/agents, told apart by 'role'
STANDARDS = {"member": "member-standards", "reviewer": "reviewer-standards"}
VERDICTS = ("accept", "minor-revision", "major-revision", "reject")
FROZEN = "under-review.txt"  # in final/: what the reviewer was given, as sha256 lines
SHEET = "checks/claims-sheet.md"  # each cited sentence beside its sources' words, made anew for every round
PARTS = {  # a split final review: nobody checks long work for all of this well in one pass
    "sources": "Does each source the conclusions rest on exist, and does it say what the work claims?",
    "numbers": "Does each figure the conclusions rest on trace to its origin, recompute and rerun?",
}
LATER = ("Each earlier finding", "New findings")
SECTIONS = {  # what a finished record must have something under: (first round, later rounds)
    "lead": (("Scope", "Part A", "What was checked", "Part B"), (*LATER, "Part B")),
    "part": (("Coverage", "Findings"), ("Coverage", *LATER)),
    "sources": (("Coverage", "Citations against the text", "Findings"), ("Coverage", "Citations against the text", *LATER)),
    "stage": (("Coverage", "Findings", "What the next stage may rely on"),) * 2,
}


CITATIONS = """## Citations against the text: every one, not a sample
<!-- Counts: citations in the text, distinct references, checked in the body, in the abstract only, not checked.
Then every mismatch, and every reference listed but not cited or cited but not listed. No citations at all: say so -->

"""


class TeamError(Exception):
    pass


def meta(path):
    """Top-level 'key: value' pairs from a file's frontmatter."""
    if not path.is_file():
        raise TeamError(f"{path} is missing")
    text = path.read_text(encoding="utf-8-sig")
    m = re.match(r"---\r?\n(.*?)\r?\n---\r?\n", text, re.S)
    if not m:
        raise TeamError(f"{path}: must start with '---' frontmatter")
    return dict(re.findall(r"^([\w-]+):[ \t]*(.*?)[ \t]*$", m.group(1), re.M))


def set_meta(path, key, value):
    meta(path)  # validates the frontmatter
    text = path.read_text(encoding="utf-8-sig")
    head, body = re.match(r"(---\r?\n.*?\r?\n---\r?\n)(.*)", text, re.S).groups()
    new, n = re.subn(rf"^{re.escape(key)}:.*$", lambda _: f"{key}: {value}".rstrip(), head, count=1, flags=re.M)
    if not n:  # a record from before this field existed
        new = head[: -len("---\n")] + f"{key}: {value}\n---\n"
    write(path, new + body)


def sections(text):
    """{heading: what is under it} for '## ' headings, ignoring the template's comments."""
    text = re.sub(r"<!--.*?-->", "", text, flags=re.S)
    parts = re.split(r"(?m)^## +(.+?)[ \t]*$", text)
    return {h: b.strip() for h, b in zip(parts[1::2], parts[2::2])}


def gaps(text, wanted):
    """Which wanted sections are missing or empty. An untouched template is not a finished record."""
    have = sections(text)
    return [w for w in wanted if not any(b for h, b in have.items() if h.startswith(w))]


def read(path):
    return path.read_text(encoding="utf-8-sig")


def ids(text):
    return [t for t in re.split(r"[,\s]+", text or "") if t]


def requests(project):
    """{id: text} from the brief's numbered list: R1, R2 are asked for; C1, C2 bind all the work."""
    body = next((b for h, b in sections(read(project / "brief.md")).items() if h.startswith("What the client asked for")), "")
    out = {}
    for line in filter(str.strip, body.splitlines()):
        m = re.fullmatch(r"[-*]\s+\**([RC]\d+)\**\s*:\**\s*(\S.*?)\s*", line)
        if not m or m[1] in out:  # a line dropped quietly is a request dropped quietly
            raise TeamError(f"brief.md, 'What the client asked for': write each on one line with its own number, "
                            f"as '- R1: ...' or '- C1: ...'; cannot use: {line.strip()}")
        out[m[1]] = m[2]
    return out


def unmentioned(wanted, text):
    return [r for r in wanted if not re.search(rf"\b{r}\b", text)]


def filled(path):
    return path.is_file() and bool(path.read_text(encoding="utf-8-sig").strip())


def said(a, what):
    words = " ".join((a.said or "").split())
    if not words:
        raise TeamError(f'{what} is the client\'s decision; quote what they wrote: --said "..."')
    return words


def write(path, text):
    path.write_text(text, encoding="utf-8", newline="\n")


def seal(entry):
    return hashlib.sha256(json.dumps({k: v for k, v in entry.items() if k != "seal"}, ensure_ascii=False,
                                     sort_keys=True).encode("utf-8")).hexdigest()


def audit_lines():
    path = ROOT / "memory/audit.jsonl"
    return [line for line in read(path).splitlines() if line.strip()] if path.is_file() else []


def record(what, text, **more):
    """Add a step to the audit trail. Each entry carries the seal of the one before."""
    lines = audit_lines()
    try:
        before = json.loads(lines[-1])["seal"] if lines else ""
    except (ValueError, KeyError, TypeError):
        before = "unreadable"  # do not stop the work; 'audit' reports the break
    entry = {"at": f"{datetime.datetime.now():%Y-%m-%d %H:%M:%S}", "what": what, "text": text, **more, "before": before}
    entry["seal"] = seal(entry)
    (ROOT / "memory").mkdir(exist_ok=True)
    with open(ROOT / "memory/audit.jsonl", "a", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps(entry, ensure_ascii=False) + "\n")


def substance(path):
    """A profile as the client approved it: without the approval itself, or lessons added since."""
    text = read(path).replace("\r\n", "\n").partition("\n## Lessons\n")[0]
    return digest(re.sub(r"(?m)^approved:.*$", "", text, count=1))


def audit(a):
    entries, broken, before = [], [], ""
    for n, line in enumerate(audit_lines(), 1):
        try:
            e = json.loads(line)
            if e["seal"] != seal(e):
                broken.append(f"entry {n} was changed after it was written")
            elif e["before"] != before:
                broken.append(f"something was removed, added or moved just before entry {n}")
            before = e["seal"]
            entries.append(e)
        except (ValueError, KeyError, TypeError):
            broken.append(f"entry {n} cannot be read")
            before = "unreadable"
    for e in entries[-a.limit:] if a.limit > 0 else []:
        print(f"{e['at']} {e['what']}: {e['text']}")
    print(f"\n{len(entries)} entries; " + ("the record is intact" if not broken else "THE RECORD IS NOT INTACT:\n  " + "\n  ".join(broken)))
    approved = {(e.get("kind"), e.get("slug")): e.get("profile") for e in entries if e.get("what") == "approval" and e.get("slug")}
    old = ROOT / "memory/approvals.log"
    earlier = read(old) if old.is_file() else ""
    for kind, _, path in profiles():
        if problems(kind, path) or meta(path)["approved"] != "yes":
            continue
        seen = approved.get((kind, path.stem))
        if seen and seen != substance(path):
            print(f"note: {kind} {path.stem} was changed after the client approved it; show them the change")
        elif not seen and f" {kind} {path.stem}: " not in earlier:
            print(f"note: {kind} {path.stem} is marked approved, but the client's words are not on record")
    return 1 if broken else 0


def log(project, text):
    with open(project / "log.md", "a", encoding="utf-8", newline="\n") as f:
        f.write(f"- {datetime.datetime.now():%Y-%m-%d %H:%M} [record] {text}\n")
    record("project", text, project=project.name)


def kind_of(path):
    """Which tier a file in .claude/agents belongs to, from its 'role'."""
    try:
        return "reviewer" if meta(path).get("role", "").strip().lower() == "reviewer" else "member"
    except TeamError:
        return "member"


def profiles():
    """[(kind, folder, path)] for every profile: mentors, then reviewers, then members."""
    out = [("mentor", "mentors", p) for p in sorted((ROOT / "mentors").glob("*.md"))]
    agents = sorted((ROOT / ".claude/agents").glob("*.md"))
    for kind in AGENT_KINDS:
        out += [(kind, ".claude/agents", p) for p in agents if kind_of(p) == kind]
    return out


def person_file(kind, slug):
    if not re.fullmatch(r"[a-z0-9]+(-[a-z0-9]+)*", slug):
        raise TeamError(f"'{slug}' is not a valid slug (lowercase letters, digits, hyphens)")
    folder = ROOT / ("mentors" if kind == "mentor" else ".claude/agents")
    path = folder / f"{slug}.md"
    if not path.is_file():
        raise TeamError(f"no {kind} '{slug}' ({path})")
    if kind in AGENT_KINDS and kind_of(path) != kind:
        raise TeamError(f"'{slug}' is a {kind_of(path)}, not a {kind}")
    return path


def agent_file(slug):
    """A member or a reviewer by slug. A reviewer may be commissioned to review the client's own
    material; what they may never do is gate a project they worked on."""
    if not re.fullmatch(r"[a-z0-9]+(-[a-z0-9]+)*", slug):
        raise TeamError(f"'{slug}' is not a valid slug (lowercase letters, digits, hyphens)")
    path = ROOT / ".claude/agents" / f"{slug}.md"
    if not path.is_file():
        raise TeamError(f"no member or reviewer '{slug}' ({path})")
    return path


def problems(kind, path):
    try:
        m = meta(path)
    except TeamError as e:
        return [str(e)]
    out = []
    required = ["name", "display-name", "description", "triggers", "approved"]
    required += ["role"] if kind in AGENT_KINDS else []
    out += [f"missing '{k}'" for k in required if not m.get(k)]
    out += [f"unfilled '{k}' left from the template" for k in m if "[" in m[k]]
    if m.get("name") != path.stem:
        out.append("'name' must match the file name")
    body = path.read_text(encoding="utf-8-sig")
    if kind in AGENT_KINDS and f"- {STANDARDS[kind]}" not in body:
        out.append(f"'skills' must include {STANDARDS[kind]}")
    out += [f"its role skill '{s}' is missing: .claude/skills/{s}/SKILL.md" for s in
            re.findall(r"(?m)^  - (role-[a-z0-9-]+)\s*$", body.partition("\n---")[0]) if not (ROOT / f".claude/skills/{s}/SKILL.md").is_file()]
    if re.search(r"\[[A-Za-z][^\]\n]+\](?!\()", body.partition("\n## Lessons\n")[0]):
        out.append("unfilled [Placeholder] left from the template")
    return out


def clashes(only=None):
    """Triggers that two people share: a request with one of them summons nobody until someone chooses."""
    owners = {}
    for kind, _, path in profiles():
        if not problems(kind, path):
            for t in re.split(r"[,，]", meta(path)["triggers"]):
                if t.strip():
                    owners.setdefault(t.strip().lower(), []).append(path.stem)
    return [f"'{t}' is a trigger of {' and '.join(who)}" for t, who in owners.items()
            if len(who) > 1 and (only is None or only in who)]


def find_project(name):
    base = ROOT / "projects"
    if name:
        wanted = Path(name).name
        hits = [p for p in base.glob("*") if (p / "brief.md").is_file() and p.name == wanted]
        hits = hits or [p for p in base.glob("*") if (p / "brief.md").is_file() and wanted in p.name]
        if len(hits) == 1:
            return hits[0]
        if hits:
            raise TeamError(f"'{name}' matches several projects: " + ", ".join(p.name for p in hits))
    raise TeamError(f"no project '{name}' in {base}")


def tasks(project):
    """{task id: (folder, meta)} in numeric order."""
    found = {}
    for f in project.glob("tasks/*/task.md"):
        m = meta(f)
        found[m["id"]] = (f.parent, m)
    return dict(sorted(found.items(), key=lambda kv: int(kv[0][1:])))


def needs(m):
    return ids(m.get("needs"))


def build_index():
    lines = ["# Team index", "", "Generated by `scripts/team.py`. Do not edit; change the profiles instead.", ""]
    for kind in ("mentor", "reviewer", "member"):
        lines += [f"## {kind.capitalize()}s", "", "| Slug | Name | What they do | Triggers | Approved |", "|---|---|---|---|---|"]
        for _, folder, path in [p for p in profiles() if p[0] == kind]:
            if problems(kind, path):
                lines.append(f"| [{path.stem}]({folder}/{path.name}) | | **Profile has errors; run `team.py roster`** | | |")
                continue
            m = meta(path)
            cells = [m[k].replace("|", "/") for k in ("display-name", "description", "triggers", "approved")]
            lines.append(f"| [{path.stem}]({folder}/{path.name}) | " + " | ".join(cells) + " |")
        lines.append("")
    write(ROOT / "TEAM_INDEX.md", "\n".join(lines))


def roster(_):
    bad = False
    build_index()
    for kind in ("mentor", "reviewer", "member"):
        print(f"{kind.upper()}S")
        for _, _, path in [p for p in profiles() if p[0] == kind]:
            errs = problems(kind, path)
            if errs:
                bad = True
                print(f"  {path.stem}: ERROR " + "; ".join(errs))
                continue
            m = meta(path)
            state = "approved" if m["approved"] == "yes" else "NOT YET APPROVED"
            print(f"  {path.stem} | {m['display-name']} | {state}\n      {m['description']}")
    for c in clashes():
        print(f"warning: {c}; make one of them more specific")
    return 1 if bad else 0


def mentor_problems(project):
    slug = meta(project / "brief.md").get("mentor")
    if not slug:
        return ["no mentor named in brief.md"]
    try:
        approved = meta(person_file("mentor", slug)).get("approved") == "yes"
    except TeamError as e:
        return [str(e)]
    return [] if approved else [f"the client has not approved mentor '{slug}'"]


def reviewers(project):
    """The lead reviewer, then whoever checks stages, sources and numbers, if that is someone else."""
    b = meta(project / "brief.md")
    return list(dict.fromkeys(s for s in (b.get("reviewer"), b.get("checker")) if s))


def reviewer_problems(project):
    """Why the named reviewers cannot gate this project."""
    b = meta(project / "brief.md")
    if not b.get("reviewer"):
        return ["no reviewer named in brief.md"]
    out = []
    for slug in reviewers(project):
        if slug == b.get("mentor"):
            out.append("the reviewer cannot be the mentor")
            continue
        try:
            path = person_file("reviewer", slug)
        except TeamError as e:
            out.append(str(e))
            continue
        if meta(path).get("approved") != "yes":
            out.append(f"the client has not approved reviewer '{slug}'")
        own = [t for t, (_, m) in tasks(project).items() if m["member"] == slug]
        if own:
            out.append(f"reviewer '{slug}' did {', '.join(own)} and cannot review their own work")
    return out


def digest(text):
    return hashlib.sha256(text.strip().encode("utf-8")).hexdigest()[:12]


def terms(project):
    """What the client's approval of the plan covers. Kept in plan.md, so a later change shows."""
    b = meta(project / "brief.md")
    return {
        "agreed": digest(re.sub(r"\A---\n.*?\n---\n", "", read(project / "plan.md"), count=1, flags=re.S)),
        "requests": digest("\n".join(f"{k}: {v}" for k, v in requests(project).items())),
        **{k: b.get(k, "") for k in ("reviewer", "checker", "review")},
    }


def agreement_problems(project):
    """Is the work still what the client agreed to, judged by whom they agreed to?"""
    plan = meta(project / "plan.md")
    if plan.get("approved") != "yes":
        return ["the client has not approved the plan"]
    out = []
    for key, now in terms(project).items():
        if key not in plan or plan[key] == now:  # a record from before this field existed has nothing to compare
            continue
        what = {"agreed": "plan.md changed", "requests": "the numbered requests in brief.md changed"}.get(key)
        out.append(f"{what} after the client approved it; show them the change and approve it again" if what else
                   f"the client agreed to {key} '{plan[key]}'; to change that, approve the plan again")
    return out


def approve(a):
    words = said(a, "this approval")
    if a.kind == "plan":
        project = find_project(a.name)
        blockers = mentor_problems(project) + reviewer_problems(project)
        brief = meta(project / "brief.md")
        if brief.get("review", "single") not in ("split", "single"):
            blockers.append("brief.md: 'review' must be split or single")
        for name, wanted in (("brief.md", ("Client's request", "Goal")),
                             ("plan.md", ("Core question", "Agreed expectation"))):
            blockers += [f"{name}: nothing under '{g}'"
                         for g in gaps((project / name).read_text(encoding="utf-8-sig"), wanted)]
        asked = requests(project)
        wanted = [r for r in asked if r[0] == "R"]
        if not wanted:
            blockers.append("brief.md: number what the client asked for, as '- R1: ...'")
        plan = sections(read(project / "plan.md"))
        table = next((b for h, b in plan.items() if h.startswith("Tasks")), "")
        if any("If the results look like X" in b for b in plan.values()):
            blockers.append("plan.md: 'Decision tree' still holds the template's example; say which result leads to which "
                            "recommendation, before anyone knows the result")
        blockers += [f"plan.md: no task serves {r}: {asked[r]}" for r in unmentioned(wanted, table)]
        if blockers:
            raise TeamError("the plan is not ready to approve:\n  " + "\n  ".join(blockers))
        for key, value in {"approved": "yes", **terms(project)}.items():
            set_meta(project / "plan.md", key, value)
        log(project, f'Client approved the plan, reviewed by {" and ".join(reviewers(project))}'
                     f' ({brief.get("review") or "single"}): "{words}"')
    else:
        path = person_file(a.kind, a.name)
        errs = problems(a.kind, path)
        if errs:
            raise TeamError(f"{path}: " + "; ".join(errs))
        set_meta(path, "approved", "yes")
        (ROOT / "memory").mkdir(exist_ok=True)
        with open(ROOT / "memory/approvals.log", "a", encoding="utf-8", newline="\n") as f:
            f.write(f'{datetime.datetime.now():%Y-%m-%d %H:%M} {a.kind} {a.name}: "{words}"\n')
        record("approval", f'{a.kind} {a.name}: "{words}"', kind=a.kind, slug=a.name, profile=substance(path))
        build_index()
        for c in clashes(a.name):
            print(f"warning: {c}; make one of them more specific")
    print(f"approved: {a.kind} {a.name}")


def new(a):
    today = datetime.date.today().isoformat()
    slug = re.sub(r"[^\w]+", "-", a.title.lower()).strip("-_")[:50].strip("-_")
    if not slug:
        raise TeamError("the title needs at least one letter or digit")
    project, n = ROOT / "projects" / f"{today}-{slug}", 2
    while project.exists():
        project, n = ROOT / "projects" / f"{today}-{slug}-{n}", n + 1
    (project / "tasks").mkdir(parents=True)
    (project / "final").mkdir()
    (project / "inputs").mkdir()
    title = " ".join(a.title.split())
    write(project / "brief.md", f"""---
title: {title}
created: {today}
mentor:
reviewer:
checker:
review: split
status: open
---

# Brief: {title}

## Client's request, word for word

## What the client asked for, numbered
<!-- One line each, so nothing is dropped on the way. "- R1: ..." for each thing they want back;
"- C1: ..." for each limit that binds all the work, such as confidentiality or length -->

## Goal

## Audience, and what they will do with the result

## Context and materials
<!-- Put the client's files in inputs/, or list their paths here -->

## Constraints

## Finished result, and how the client will judge it

## Assumptions not yet confirmed
""")
    write(project / "plan.md", f"""---
approved: no
---

# Plan: {title}

## Core question

## Agreed expectation

## Constraints: real and theoretical

## Approach

## Tasks and members
| Task | Member | Deliverable | Serves | Needs |
|---|---|---|---|---|

## Decision tree
If the results look like X, then A. If they look like Y, cut losses and pivot to B.

## Weakest link in this plan
""")
    write(project / "log.md", f"# Log: {title}\n\nClient requests, replies, decisions and approvals, oldest first.\n\n")
    log(project, "Project created.")
    print(project)


def templates(kind):
    """{name: path} of the templates in role_template/ that make this kind of profile."""
    out = {}
    for path in sorted((ROOT / "role_template").glob("*-template.md")):
        text = read(path)
        made = next((k for k in AGENT_KINDS if f"\n  - {STANDARDS[k]}\n" in text), "mentor")
        if made == kind:
            out[path.name[:-len("-template.md")]] = path
    return out


CRAFT = "{{craft:"  # a slot about the role itself, filled once in the template; [slots] are filled in each profile


def list_templates(a):
    """What is in role_template/, so that nobody makes a template twice."""
    for kind in [a.kind] if a.kind else ["mentor", *AGENT_KINDS]:
        print(f"{kind.upper()}")
        for name, path in templates(kind).items():
            text = read(path)
            role = re.search(r"(?m)^role: (.+)$", text)
            use = re.search(r"(?m)^For (.+)$", text.split("-->")[0])
            note = "base for new templates, not for people" if (kind, name) == ("member", "member") else \
                   use[1] if use else "general"
            print(f"  {name} | {role[1] if role and '[' not in role[1] else kind} | {note}"
                  + (" | NOT FINISHED" if CRAFT in text else ""))


def new_template(a):
    """A template for a role that has none, made from the general one of its kind and kept for next time."""
    role = " ".join(a.role.split())
    if not re.fullmatch(r"[a-z0-9]+(-[a-z0-9]+)*", a.name):
        raise TeamError(f"'{a.name}' is not a valid name (lowercase letters, digits, hyphens)")
    if not role or re.search(r"[\[\]{}:#]", role):
        raise TeamError("--role is a few plain words, such as \"survey designer\"")
    path = ROOT / f"role_template/{a.name}-template.md"
    if path.exists():
        raise TeamError(f"{path} is already there; use it")
    if a.kind == "member":
        for name, other in templates("member").items():
            if re.search(rf"(?mi)^role: {re.escape(role)}$", read(other)):
                raise TeamError(f"the template '{name}' is already for the role '{role}'; use it")
    base = ROOT / f"role_template/{a.kind}-template.md"
    if not base.is_file():
        raise TeamError(f"{base} is missing")
    text = read(base).replace("\r\n", "\n").replace('--name "<Name>"', f'--name "<Name>" --template {a.name}', 1)
    text = text.replace("\nOnly ", f"\nFor a {role} who {CRAFT} one line, when to use this template}}}}\nOnly ", 1)
    text = text.replace("[exactly one role]", role).replace("[role]", role).replace("[Role].", f"{role[0].upper()}{role[1:]}.")
    text = re.sub(r"(?m)^(## Core concepts.*)$", rf"\1\n- {CRAFT} what everyone in this role must know, in any field; one line each}}}}", text, count=1)
    good = "## What counts as good work here" if a.kind == "mentor" else "## What good work looks like in this role"
    text = text.replace(good, f"{good}\n- {CRAFT} checks that hold for this role in any field; one line each}}}}", 1)
    if a.kind == "member":  # the other general templates already name skills for their role
        slot = "- [Skill for this field"
        text = text.replace(slot, f"- {CRAFT} installed skills that suit this role, and when to use each}}}}\n{slot}", 1)
    write(path, text)
    record("template", f"{a.kind} {a.name}, for the role {role}")
    print(f"{path}\nReplace every {CRAFT}...}}}} from research on how this role works. Leave the [brackets] for each profile, "
          f"and keep the client, the project and any one field out of it. Then: draft {a.kind} <slug> --name \"<Name>\" --template {a.name}")


def draft(a):
    """A new profile from its template, so that nobody has to be improvised."""
    if not re.fullmatch(r"[a-z0-9]+(-[a-z0-9]+)*", a.slug):
        raise TeamError(f"'{a.slug}' is not a valid slug (lowercase letters, digits, hyphens)")
    taken = [p for k, _, p in profiles() if p.stem == a.slug or (not problems(k, p) and meta(p)["display-name"] == a.name)]
    if taken:
        raise TeamError(f"that name is taken: {taken[0]}")
    choices = templates(a.kind)
    usable = [n for n in choices if (a.kind, n) != ("member", "member")]  # the general one is only a base for others
    name = a.template or (usable[0] if len(usable) == 1 else None)
    if name not in usable:
        problem = f"there is no {a.kind} template '{name}' to draft from" if name else "say which role template with --template"
        raise TeamError(f"{problem}. In role_template/: {', '.join(usable) or 'none'}. If none is for this role, make one "
                        f"first: new-template {a.kind} <name> --role \"<role>\"")
    template = choices[name]
    if CRAFT in read(template):
        raise TeamError(f"{template} is not finished: replace every {CRAFT}...}}}} in it first")
    path = ROOT / ("mentors" if a.kind == "mentor" else ".claude/agents") / f"{a.slug}.md"
    text = re.sub(r"\A\s*<!--.*?-->\s*", "", read(template), count=1, flags=re.S)
    path.parent.mkdir(parents=True, exist_ok=True)
    write(path, text.replace("[Name]", a.name))
    set_meta(path, "name", a.slug)
    set_meta(path, "display-name", a.name)
    record("draft", f"{a.kind} {a.slug} ({a.name}), from the {name} template")
    print(f"{path}\nFill every [bracket] from research done now, not from memory. Show the client the result; "
          f"when they agree: approve {a.kind} {a.slug} --said \"...\"")


LESSON_KINDS = {"works": "### What works", "avoid": "### What to avoid"}


def learn(a):
    """One lesson, filed under its heading at the end of a profile."""
    hits = [p for _, _, p in profiles() if p.stem == a.slug]
    if not hits:
        raise TeamError(f"nobody is called '{a.slug}'")
    what, when = " ".join(a.what.split()), " ".join(a.when.split())
    if not what or not when:
        raise TeamError("a lesson needs what to do or avoid, and --when it applies")
    if len(what) + len(when) > 400:
        raise TeamError("too long for a profile that is read on every job; keep it under 400 characters, "
                        "or save the detail with memory.py add lesson")
    text = read(hits[0]).rstrip() + "\n"
    if "\n## Lessons\n" not in text:
        text += "\n## Lessons\n"
    head, mark, tail = text.partition("\n## Lessons\n")
    title, line = LESSON_KINDS[a.kind], f"- When {when}: {what} ({datetime.date.today().isoformat()})"
    if what.lower() in tail.lower():
        raise TeamError("that lesson is already there")
    if title in tail:
        at = tail.index(title) + len(title)
        end = tail.find("\n### ", at)
        end = len(tail) if end < 0 else end
        tail = tail[:end].rstrip() + "\n" + line + "\n" + (("\n" + tail[end:].lstrip("\n")) if tail[end:].strip() else "")
    else:
        tail = (tail.rstrip() + "\n" if tail.strip() else "") + f"\n{title}\n{line}\n"
    write(hits[0], head + mark + tail)
    record("lesson", f"{a.slug}, {a.kind}: {line[2:]}")
    print(f"added to {hits[0]}")


DEBATE = ("Criteria", "Options", "Opening positions", "Cross-examination", "Agreed", "Disputed", "Trade-offs",
          "Recommendation", "Dissent")


def debate(a):
    """The record of a debate, with a place for each voice."""
    question, voices = " ".join(a.question.split()), list(dict.fromkeys(ids(a.voices)))
    if not 2 <= len(voices) <= 4:
        raise TeamError("a debate needs two to four different voices")
    project = find_project(a.project) if a.project else None
    people, names, blockers = {p.stem: (k, p) for k, _, p in profiles() if not problems(k, p)}, {}, []
    for v in voices:
        if v not in people:
            blockers.append(f"nobody usable is called '{v}'; create that expert first")
            continue
        names[v] = meta(people[v][1])["display-name"]
        if meta(people[v][1])["approved"] != "yes":
            blockers.append(f"the client has not approved '{v}'")
        if project and v in reviewers(project):
            blockers.append(f"'{v}' reviews this project and has to come to it cold")
    if blockers:
        raise TeamError("cannot open the debate:\n  " + "\n  ".join(blockers))
    folder = (project or ROOT / "projects") / "debates"
    folder.mkdir(parents=True, exist_ok=True)
    slug = re.sub(r"[^\w]+", "-", question.lower()).strip("-_")[:50].strip("-_") or "debate"
    path, n = folder / f"{datetime.date.today().isoformat()}-{slug}.md", 2
    while path.exists():
        path, n = folder / f"{datetime.date.today().isoformat()}-{slug}-{n}.md", n + 1
    each = "\n\n".join(f"### {names[v]}" for v in voices)
    write(path, f"""---
question: {question}
voices: {", ".join(voices)}
decided: no
---

# Debate: {question}

## Criteria for a good outcome

## Options

## Opening positions
<!-- Given in parallel; nobody saw another's answer -->

{each}

## Cross-examination
<!-- Who answered which point, quoted, and whether anyone moved. If a voice was missing, say who was added and when -->

## Agreed

## Disputed
<!-- Each disagreement, and the assumption or value behind it -->

## Trade-offs
<!-- For each option: what you gain, what you give up, when it is the right choice -->

## Recommendation
<!-- With the reason, and what would reverse it -->

## Dissent
<!-- The best argument against the recommendation, unsoftened -->
""")
    record("debate", f"opened between {', '.join(voices)}: {question}", **({"project": project.name} if project else {}))
    print(path)


def decide(a):
    path = Path(a.file).resolve()
    if path.parent.name != "debates" or not path.is_relative_to((ROOT / "projects").resolve()):
        raise TeamError("that is not a debate record")
    m, words = meta(path), said(a, "the outcome of a debate")
    if m.get("decided") != "no":
        raise TeamError(f"already decided on {m.get('decided')}")
    have = sections(read(path))
    blockers = [f"nothing under '{g}'" for g in gaps(read(path), DEBATE)]
    opening = next((b for h, b in have.items() if h.startswith("Opening positions")), "")
    parts = re.split(r"(?m)^### +(.+?)[ \t]*$", opening)
    blockers += [f"no opening position from {who}" for who, body in zip(parts[1::2], parts[2::2]) if not body.strip()]
    if blockers:
        raise TeamError("the debate record is not complete:\n  " + "\n  ".join(blockers))
    set_meta(path, "decided", datetime.date.today().isoformat())
    with open(path, "a", encoding="utf-8", newline="\n") as f:
        f.write(f'\n## The client\'s decision\n\n"{words}"\n')
    record("decision", f'{m["question"]}: "{words}"')
    print("recorded. Save it for later work too: memory.py add decision \"<decision>\" --why \"<reason>\" "
          "--limits \"<what would reverse it>\" --by <mentor slug>")


def must_be_working(project):
    state = meta(project / "brief.md")["status"]
    if state not in WORKING:
        raise TeamError(f"the project is '{state}', so the work is frozen; first: set {project.name} project revising")


def add_task(a):
    project = find_project(a.project)
    must_be_working(project)
    agent_file(a.member)
    if a.member in reviewers(project):
        raise TeamError(f"'{a.member}' is this project's reviewer and takes no part in the work; "
                        "appoint a different reviewer to gate it")
    existing = tasks(project)
    wanted = needs({"needs": a.needs})
    unknown = [t for t in wanted if t not in existing]
    if unknown:
        raise TeamError("unknown task in --needs: " + ", ".join(unknown))
    asked, serves = requests(project), ids(a.serves)
    unknown = [r for r in serves if r not in asked or r[0] != "R"]
    if unknown:
        raise TeamError("--serves takes the R numbers in brief.md; unknown: " + ", ".join(unknown))
    carried = "\n".join(f"- {r}: {text}" for r, text in asked.items() if r in serves or r[0] == "C")
    tid = f"T{max((int(t[1:]) for t in existing), default=0) + 1}"
    folder = project / "tasks" / f"{tid}-{a.member}"
    (folder / "output").mkdir(parents=True)
    title = " ".join(a.title.split())
    write(folder / "task.md", f"""---
id: {tid}
title: {title}
member: {a.member}
serves: {", ".join(serves)}
needs: {", ".join(wanted)}
status: draft
alignment: required
---

# {tid}: {title}

## The part of the client's request this serves
<!-- In the client's words. R is what to deliver, C binds everything you hand over -->
{carried}

## What to do

## Inputs (paths)

## Done means

## Checkpoints: stop and report to the mentor

## Out of scope
""")
    write(folder / "progress.md", f"# Progress: {tid}\n\n")
    print(folder)


def review_files(project):
    """{file: which part of the final review it holds}, the lead's own file last."""
    parts = PARTS if meta(project / "brief.md").get("review") == "split" else ()
    return {**{project / f"final/review-{p}.md": p for p in parts}, project / "final/review.md": "lead"}


def snapshot(project, folders=None):
    """{relative path: sha256} of everything a reviewer is asked to judge: all of it, or some tasks."""
    own = {project / "final" / n for n in ("review.md", FROZEN, *(f"review-{p}.md" for p in PARTS))}
    where = [project / "final", *project.glob("tasks/*")] if folders is None else folders
    files = [f for d in where for pattern in (("**/*",) if d.name == "final" else ("output/**/*", "report.md"))
             for f in d.glob(pattern)]
    return {f.relative_to(project).as_posix(): hashlib.sha256(f.read_bytes()).hexdigest()
            for f in files if f.is_file() and f not in own and "__pycache__" not in f.parts}


def freeze(record, files):
    write(record, "".join(f"{h}  {n}\n" for n, h in sorted(files.items())))
    return len(files)


def differences(record, now, under=""):
    """What differs from the files a reviewer was given."""
    if not record.is_file():
        return [f"{record.parent.name}/{record.name} is missing, so nothing shows what was reviewed"]
    then = {name: h for h, name in (line.split("  ", 1) for line in read(record).splitlines() if line)
            if name.startswith(under)}
    return ([f"added: {n}" for n in sorted(now.keys() - then)] + [f"removed: {n}" for n in sorted(then.keys() - now)]
            + [f"changed: {n}" for n in sorted(then.keys() & now) if then[n] != now[n]])


def changes(project):
    return differences(project / "final" / FROZEN, snapshot(project))


def verdict(path):
    return (meta(path).get("verdict", "") if path.is_file() else "").lower() or "pending"


def strictest(project):
    """The hardest verdict in the final review so far, whoever gave it."""
    return max((v for v in map(verdict, review_files(project)) if v in VERDICTS), key=VERDICTS.index, default="pending")


def last_round(path):
    return re.split(r"(?m)^# Round \d+[ \t]*$", read(path))[-1]


def unfinished(path, kind):
    """Why this file is not yet a review."""
    if not path.is_file():
        return [f"there is no {path.parent.name}/{path.name}"]
    found, m = verdict(path), meta(path)
    out = [] if found in VERDICTS else [f"{path.name}: the verdict is '{found}'; the reviewer sets one of: {', '.join(VERDICTS)}"]
    wanted = SECTIONS[kind][int(m.get("round") or 1) > 1] + (LATER[:1] if m.get("follows") else ())
    return out + [f"{path.name} has nothing under '{g}' in the latest round" for g in gaps(last_round(path), wanted)]


def review_problems(project):
    """Why the final review is not finished."""
    out = [w for path, part in review_files(project).items() for w in unfinished(path, part if part in SECTIONS else "part")]
    lead, hardest = verdict(project / "final/review.md"), strictest(project)
    if lead in VERDICTS and VERDICTS.index(lead) < VERDICTS.index(hardest):
        out.append(f"review.md says '{lead}' but a part of the review says '{hardest}'; the whole cannot be better than its parts")
    return out


def bottom_line(project):
    return next((b for h, b in sections(last_round(project / "final/review.md")).items() if h.startswith("Part B")), "")


def start_review(project):
    """Create the review files, or open the next round. A round withdrawn before any verdict is reused."""
    brief, files = meta(project / "brief.md"), review_files(project)
    again = strictest(project) != "pending"
    changed = "\n".join(f"- {c}" for c in changes(project)) or "- none"
    for path, part in files.items():
        who = brief["reviewer"] if part == "lead" else brief.get("checker") or brief["reviewer"]
        head = f"---\nreviewer: {who}\nverdict: pending\nround: 1\n---\n\n"
        title = brief.get("title", project.name)
        if not path.is_file():
            write(path, head + (f"""# Review: {title}

Written by the reviewer only.

## Scope, competence and independence
<!-- What was reviewed, which files were opened, where expertise is lacking -->

## Part A: findings, to the mentor
<!-- Worst first. Each: where it is, what is wrong, the evidence, severity, what would resolve it -->

## What was checked and found sound
<!-- So nobody mistakes unopened parts for verified ones -->

## Part B: the bottom line, for the client
<!-- Three to six sentences the client gets word for word -->
""" if part == "lead" else f"""# Review of the {part}: {title}

{PARTS[part]} Written by the reviewer only.

## Coverage: what was opened and checked, out of how many
<!-- Counts, and how you chose. Name what you did not open -->

{CITATIONS if part == "sources" else ""}## Findings, worst first
<!-- Each: where it is, what is wrong, the evidence, severity, what would resolve it. "None" is a finding -->
"""))
            continue
        set_meta(path, "reviewer", who)
        if not again:
            continue
        rnd = int(meta(path).get("round") or 1) + 1
        set_meta(path, "round", str(rnd))
        set_meta(path, "verdict", "pending")
        with open(path, "a", encoding="utf-8", newline="\n") as f:
            f.write(f"\n---\n\n# Round {rnd}\n\n## Files changed since round {rnd - 1}, recorded by team.py\n{changed}\n\n"
                    + ("" if part == "lead" else "## Coverage: what was opened and checked, out of how many\n\n")
                    + (CITATIONS if part == "sources" else "")
                    + "## Each earlier finding: resolved, partly resolved or unresolved\n\n## New findings\n"
                    + ("\n## Part B: the bottom line, for the client\n" if part == "lead" else ""))
    return int(meta(project / "final/review.md")["round"])


def stage_checks(project):
    """{check id: path} in numeric order."""
    found = {f.stem: f for f in project.glob("checks/S*.md") if re.fullmatch(r"S\d+", f.stem)}
    return dict(sorted(found.items(), key=lambda kv: int(kv[0][1:])))


def last_check(project, tid):
    return next((p for p in reversed(stage_checks(project).values()) if tid in ids(meta(p).get("tasks"))), None)


def unanswered(project):
    """Findings left open in a stage check that let the work go on."""
    out = []
    for path in dict.fromkeys(filter(None, (last_check(project, t) for t in tasks(project)))):
        found = next((b for h, b in sections(read(path)).items() if h.startswith("Findings")), "")
        if verdict(path) == "accept" and not re.fullmatch(r"(?:\W|\d)*(none|no findings|无)\W*", found, re.I) \
                and not filled(path.with_name(f"{path.stem}-answer.md")):
            out.append(f"checks/{path.stem}-answer.md is missing; {path.stem} let the work go on with open findings, "
                       "so say there what was done about each")
    return out


def moved_since(project, path, folder):
    """What changed in one task's work since that check."""
    return differences(path.with_suffix(".txt"), snapshot(project, [folder]), f"tasks/{folder.name}/")


def upstream_problems(project, all_tasks, m):
    """Why the work this task builds on is not yet safe to build on."""
    out = []
    for tid in needs(m):
        folder, up = all_tasks[tid]
        path = last_check(project, tid)
        redo = f"stage {project.name} {tid}"
        if up["status"] != "accepted":
            out.append(f"needs {tid} accepted first")
        elif not path:
            out.append(f"{tid} has had no independent check, and an error in it would be copied into this work; run: {redo}")
        elif moved := moved_since(project, path, folder):
            out.append(f"{tid} is not what check {path.stem} saw ({'; '.join(moved)}); run: {redo}")
        elif verdict(path) != "waived":
            out += unfinished(path, "stage")
            if verdict(path) in VERDICTS[1:]:
                out.append(f"check {path.stem} says '{verdict(path)}'; fix {tid} and run: {redo}, "
                           "or, if the client decides to go ahead anyway, add their words with --said")
    return out


def stage(a):
    """Open an independent check of accepted tasks, before anything is built on them."""
    project = find_project(a.project)
    must_be_working(project)
    all_tasks, wanted = tasks(project), ids(a.tasks)
    blockers = [f"no task '{t}'" for t in wanted if t not in all_tasks] or agreement_problems(project) + reviewer_problems(project)
    blockers += [f"{t} is '{all_tasks[t][1]['status']}', not accepted" for t in wanted
                 if t in all_tasks and all_tasks[t][1]["status"] != "accepted"]
    follows = []
    for t in wanted if not blockers else ():
        path = last_check(project, t)
        if not path or a.said:
            continue
        found, answer = verdict(path), path.with_name(f"{path.stem}-answer.md")
        same = not moved_since(project, path, all_tasks[t][0])
        if same and found == "accept":
            blockers.append(f"check {path.stem} already accepted {t} as it stands")
        if same and found not in (*VERDICTS, "waived"):
            blockers.append(f"check {path.stem} of {t} is still open; the reviewer has not given a verdict")
        if found in VERDICTS[1:]:
            follows.append(path.stem)
            if not filled(answer):
                blockers.append(f"checks/{answer.name} is missing; answer each finding of {path.stem} there")
    if blockers or not wanted:
        raise TeamError("cannot open a stage check:\n  " + "\n  ".join(blockers or ["name at least one task"]))
    b, folders = meta(project / "brief.md"), [all_tasks[t][0] for t in wanted]
    who, follows = b.get("checker") or b["reviewer"], list(dict.fromkeys(follows))
    path = project / f"checks/S{max((int(s[1:]) for s in stage_checks(project)), default=0) + 1}.md"
    names = ", ".join(wanted)
    path.parent.mkdir(exist_ok=True)
    if a.said:
        words = said(a, "going ahead without a passing check")
        write(path, f"---\ntasks: {names}\nverdict: waived\n---\n\n# {path.stem}: {names}, no passing check\n\n"
                    f'The client chose to go ahead: "{words}"\n')
        text = f'Client went ahead on {names} without a passing check ({path.stem}): "{words}"'
    else:
        before = f"""## Each earlier finding: resolved, partly resolved or unresolved
<!-- From {", ".join(f"checks/{s}.md, answered in checks/{s}-answer.md" for s in follows)} -->

""" if follows else ""
        write(path, f"""---
reviewer: {who}
tasks: {names}
follows: {", ".join(follows)}
verdict: pending
---

# Stage check {path.stem}: {names}

Written by the reviewer only. Later work is built on this, so an error missed here is copied into all of it.

{before}## Coverage: what was opened and checked, out of how many
<!-- Counts, and how you chose. Name what you did not open -->

## Findings, worst first
<!-- Each: where it is, what is wrong, the evidence, severity, what would resolve it. "None" is a finding -->

## What the next stage may rely on, and what it may not
""")
        text = f"Stage check {path.stem} of {names} opened for {who}."
    freeze(path.with_suffix(".txt"), snapshot(project, folders))
    log(project, text)
    print(text if a.said else f"{text}\nStart {who} with this path and nothing else: {path}")


def claim_problems(project, most=20):
    """What claims.py finds in final/ that is neither fixed nor explained."""
    try:
        found, _ = claims.examine(project)
    except (claims.ClaimError, OSError, ValueError) as e:
        return [str(e)]
    if not found:
        return []
    more = [f"... and {len(found) - most} more: python scripts/claims.py check {project.name}"] if len(found) > most else []
    return [*found[:most], *more, "fix each in the text, or explain it in final/claims.csv; how: python scripts/claims.py --help"]


def set_project(a, project):
    brief, final = project / "brief.md", project / "final"
    old = meta(brief)["status"]
    allowed = PROJECT_NEXT.get(old, set())
    if a.status not in allowed:
        raise TeamError(f"the project is '{old}'; allowed next: {', '.join(sorted(allowed))}")
    blockers, found = [], verdict(final / "review.md")
    if a.status == "in-review":
        blockers = readiness(project) + reviewer_problems(project) + unanswered(project)
        if not filled(final / "report.md"):
            blockers.append("final/report.md is missing or empty")
        else:
            blockers += [f"final/report.md does not say where {r} is answered" for r in
                         unmentioned(requests(project), read(final / "report.md"))]
        if old == "revising" and strictest(project) in VERDICTS[1:] and not filled(final / "response.md"):
            blockers.append("final/response.md is missing; answer each finding there so the reviewer can check it")
        blockers += claim_problems(project)
        if not blockers:
            beside = claims.sheet(project)
            rnd = start_review(project)
            if beside:
                (project / SHEET).parent.mkdir(exist_ok=True)
                write(project / SHEET, beside)
            text = f"Round {rnd} handed to {' and '.join(reviewers(project))}; {freeze(final / FROZEN, snapshot(project))} files frozen."
    elif a.status == "revising":
        text = {"in-review": f"Back from the reviewer, verdict '{strictest(project)}'.",
                "reviewed": "Reopened after sign-off; it needs another review round.",
                "done": "Reopened after closing; it needs another review round."}[old]
    else:
        blockers = review_problems(project) + [f"not what the reviewer saw: {c}" for c in changes(project)]
        if a.status == "done":
            blockers = readiness(project) + blockers
            text = "" if blockers else f'Client approved the finished work: "{said(a, "approving the finished work")}"'
        elif found == "accept":
            text = "Reviewer signed off."
        elif not blockers:
            words = said(a, f"going ahead over a '{found}' verdict")
            text = f"Client went ahead over the reviewer's '{found}': \"{words}\""
    if blockers:
        raise TeamError(f"cannot set the project to '{a.status}':\n  " + "\n  ".join(blockers))
    set_meta(brief, "status", a.status)
    log(project, text)
    print(f"project: {old} -> {a.status}\n{text}")
    if a.status == "in-review":
        print("Start each with its path and nothing else, the last only when the others are done:")
        for path in review_files(project):
            print(f"  {meta(path)['reviewer']}: {path}")
        if beside:
            print(f"The reviewers will find each cited sentence beside its sources in {project / SHEET}")
    if a.status == "reviewed":
        print("\nGive the client this, word for word:\n\n" + bottom_line(project))
    if a.status == "done":
        print("\nBefore you leave it: save what would change the next job (team.py learn for one person's craft, "
              "memory.py add for the rest), then run memory.py scan.")


def set_status(a):
    project = find_project(a.project)
    if a.task.lower() == "project":
        return set_project(a, project)
    must_be_working(project)
    if a.said:
        raise TeamError("--said does not apply to a task: the client approves the finished work once, "
                        "with 'done', after the review. Put anything they said about a draft in log.md")
    all_tasks = tasks(project)
    if a.task not in all_tasks:
        raise TeamError(f"no task '{a.task}' in {project.name}")
    folder, m = all_tasks[a.task]
    old = m["status"]
    if a.status not in NEXT.get(old, set()):
        raise TeamError(f"{a.task} is '{old}'; allowed next: {', '.join(sorted(NEXT.get(old, [])))}")
    if a.status == "assigned":
        blockers = agreement_problems(project) + reviewer_problems(project)
        if meta(agent_file(m["member"])).get("approved") != "yes":
            blockers.append(f"the client has not approved '{m['member']}'")
        text, asked = read(folder / "task.md"), requests(project)
        if gaps(text, ("What to do",)):
            blockers.append("task.md has nothing under 'What to do', and the member starts knowing nothing else")
        if asked and not ids(m.get("serves")):
            blockers.append("task.md serves no numbered request; name one in 'serves:' or drop the task")
        blockers += [f"task.md does not carry {r} in the client's words: {asked[r]}" for r in asked
                     if (r in ids(m.get("serves")) or r[0] == "C") and asked[r] not in text]
        blockers += upstream_problems(project, all_tasks, m)
        if blockers:
            raise TeamError(f"{a.task} cannot be assigned:\n  " + "\n  ".join(blockers))
    if a.status in ("submitted", "accepted"):
        report = folder / "report.md"
        if not report.is_file() or not report.read_text(encoding="utf-8").strip():
            raise TeamError(f"{report} is missing or empty")
    if a.status == "accepted" and needs(m):
        if meta(project / "brief.md")["status"] == "open" and (blockers := upstream_problems(project, all_tasks, m)):
            raise TeamError(f"{a.task} cannot be accepted:\n  " + "\n  ".join(blockers))
        set_meta(folder / "task.md", "built-on", built_on(project, m))
    set_meta(folder / "task.md", "status", a.status)
    log(project, f"{a.task} ({m['member']}): {old} -> {a.status}")
    print(f"{a.task}: {old} -> {a.status}")


def built_on(project, m):
    """The checks this task's inputs last went through."""
    return ", ".join(p.stem for p in (last_check(project, t) for t in needs(m)) if p)


def readiness(project):
    out = agreement_problems(project)
    all_tasks = tasks(project)
    if not all_tasks:
        out.append("there are no tasks")
    out += [f"{t} is '{m['status']}', not accepted" for t, (_, m) in all_tasks.items() if m["status"] != "accepted"]
    served = {r for _, m in all_tasks.values() for r in ids(m.get("serves"))}
    out += [f"no task serves {r}: {text}" for r, text in requests(project).items() if r[0] == "R" and r not in served]
    if meta(project / "brief.md")["status"] == "open":  # later, the final reviewer is told what changed instead
        for t, (_, m) in all_tasks.items():
            if m["status"] != "accepted":
                continue
            stale = upstream_problems(project, all_tasks, m)
            if not stale and m.get("built-on", "") != built_on(project, m):
                stale = [f"accepted on {m.get('built-on') or 'no check'}, but its inputs have changed since "
                         f"({built_on(project, m)}); set it to revise and confirm it still holds"]
            out += [f"{t}: {w}" for w in stale]
    return out


def check(a):
    project = find_project(a.project)
    blockers = readiness(project)
    if blockers:
        print("not ready:\n  " + "\n  ".join(blockers))
        return 1
    state = meta(project / "brief.md")["status"]
    if state == "in-review":
        waiting = review_problems(project)
        print("with the reviewer; still missing:\n  " + "\n  ".join(waiting) if waiting else
              f"the reviewer's verdict is '{verdict(project / 'final/review.md')}'. For the client, word for word:\n\n{bottom_line(project)}")
        return 0
    if state in WORKING and filled(project / "final/report.md"):
        blockers = unanswered(project) + claim_problems(project)
        if blockers:
            print("not ready for review:\n  " + "\n  ".join(blockers))
            return 1
    nxt = {"open": "ready for the final report, then: set <project> project in-review",
           "revising": "answer the findings in final/response.md, then: set <project> project in-review",
           "reviewed": "show the client Part B, the report and the deliverables; when they approve: set <project> project done",
           "done": "done"}
    print(f"tasks all accepted; {nxt.get(state, state)}")
    return 0


def status(a):
    if a.project:
        projects = [find_project(a.project)]
    else:
        projects = sorted(p.parent for p in (ROOT / "projects").glob("*/brief.md"))
    if not projects:
        print("no projects yet")
    for p in projects:
        try:
            b, plan, all_tasks = meta(p / "brief.md"), meta(p / "plan.md"), tasks(p)
            state, found = b["status"], verdict(p / "final/review.md")
            if state in ("reviewed", "done") and found in VERDICTS[1:]:
                state += f" (client went ahead over '{found}')"
            print(f"{p.name} | {state} | mentor: {b.get('mentor') or 'none'}"
                  f" | reviewer: {' and '.join(reviewers(p)) or 'none'} | plan approved: {plan['approved']}")
            for t, (_, m) in all_tasks.items():
                tail = f" (needs {m['needs']})" if m.get("needs") else ""
                checked = last_check(p, t)
                tail += f" [{checked.stem}: {verdict(checked)}]" if checked else ""
                print(f"  {t} {m['status']:<9} {m['member']}: {m['title']}{tail}")
        except (TeamError, KeyError) as e:
            print(f"{p.name} | DAMAGED RECORD: {e}")


def main(argv=None):
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)

    def cmd(name, fn, *args):
        s = sub.add_parser(name)
        s.set_defaults(fn=fn)
        for arg in args:
            s.add_argument(arg)
        return s

    cmd("roster", roster)
    s = sub.add_parser("approve")
    s.set_defaults(fn=approve)
    s.add_argument("kind", choices=["mentor", "reviewer", "member", "plan"])
    s.add_argument("name")
    s.add_argument("--said")
    cmd("new", new, "title")
    s = cmd("add-task", add_task, "project", "member", "title")
    s.add_argument("--serves", default="")
    s.add_argument("--needs", default="")
    cmd("stage", stage, "project", "tasks").add_argument("--said")
    cmd("set", set_status, "project", "task", "status").add_argument("--said")
    cmd("status", status).add_argument("project", nargs="?")
    cmd("check", check, "project")
    s = sub.add_parser("draft")
    s.set_defaults(fn=draft)
    s.add_argument("kind", choices=["mentor", "reviewer", "member"])
    s.add_argument("slug")
    s.add_argument("--name", required=True)
    s.add_argument("--template", help="a role template, such as data-scientist; see: templates")
    s = sub.add_parser("templates")
    s.set_defaults(fn=list_templates)
    s.add_argument("kind", nargs="?", choices=["mentor", "reviewer", "member"])
    s = sub.add_parser("new-template")
    s.set_defaults(fn=new_template)
    s.add_argument("kind", choices=["mentor", "reviewer", "member"])
    s.add_argument("name")
    s.add_argument("--role", required=True)
    s = cmd("learn", learn, "slug")
    s.add_argument("kind", choices=list(LESSON_KINDS))
    s.add_argument("what")
    s.add_argument("--when", required=True)
    s = cmd("debate", debate, "question")
    s.add_argument("--voices", required=True)
    s.add_argument("--project")
    cmd("decide", decide, "file").add_argument("--said")
    cmd("audit", audit).add_argument("--limit", type=int, default=20)
    a = p.parse_args(argv)
    try:
        return a.fn(a) or 0
    except TeamError as e:
        print(f"error: {e}", file=sys.stderr)
        return 2
    except KeyError as e:
        print(f"error: a record is missing its {e} field; run team.py status to find it", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
