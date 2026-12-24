#!/usr/bin/env python3
"""Find the right mentor, reviewer or member and assemble what they need to start. Standard library only.

  summon.py --list                                 everyone, with triggers
  summon.py "<slug or task phrase>"                show the match and its boot package
      [--query "terms"]                            what to look up in memory (default: the phrase, or the triggers)
      [--task FOLDER]                              also write the memories to FOLDER/context.md

A reviewer gating a project starts cold: no memories are recalled for them outside a task folder.

A phrase summons someone only if it contains one of their complete triggers. Near misses are
listed, never guessed. Exit codes: 0 summoned, 2 error, 3 nobody matched, 4 more than one matched.
"""
import argparse
import re
import sys
from contextlib import closing
from pathlib import Path

import memory
import team


def people():
    """[(kind, path, meta)] for every valid profile."""
    return [(kind, path, team.meta(path)) for kind, _, path in team.profiles()
            if not team.problems(kind, path)]


def broken():
    """[(slug, errors)] for profiles nobody can summon until they are fixed."""
    return [(path.stem, errs) for kind, _, path in team.profiles() if (errs := team.problems(kind, path))]


def triggers(meta):
    return [t.strip() for t in re.split(r"[,，]", meta["triggers"]) if t.strip()]


def fired(trigger, phrase):
    need = memory.words(trigger)
    return bool(need) and set(need) <= set(memory.words(phrase))


def find(phrase):
    """(matches, near misses); each entry is (person, reason)."""
    everyone = people()
    for p in everyone:
        if p[1].stem == phrase.strip().lower():
            return [(p, "exact name")], []
    hits, near = [], []
    have = set(memory.words(phrase))
    for p in everyone:
        full = [t for t in triggers(p[2]) if fired(t, phrase)]
        if full:
            hits.append((p, "trigger: " + ", ".join(full)))
            continue
        shared = have & set(memory.words(p[2]["triggers"] + " " + p[2]["description"]))
        if shared:
            near.append((len(shared), p))
    near.sort(key=lambda x: (-x[0], x[1][1].stem))
    return hits, [(p, f"{n} word(s) in common") for n, p in near]


def resources(body):
    """Project files the profile cites in backticks."""
    found = []
    for name in re.findall(r"`([\w./-]+\.\w+)`", body):
        path = (team.ROOT / name).resolve()
        if path.is_file() and path.is_relative_to(team.ROOT.resolve()) and path not in found:
            found.append(path)
    return found


def package(person, reason, query, folder=None):
    kind, path, m = person
    body = path.read_text(encoding="utf-8-sig")
    if kind == "reviewer" and not folder:  # the team's memories carry the mentor's view of the work
        recalled = "None, on purpose. A reviewer who gates a project starts cold; do not brief them on what the team thinks."
    else:
        with closing(memory.connect()) as db, db:
            recalled = memory.brief_text(db, m["name"], query)
    how = ("Load the mentor skill and lead as this mentor in the main conversation" if kind == "mentor"
           else f"Start with the Agent tool, subagent_type: {m['name']}")
    state = "approved" if m["approved"] == "yes" else "NOT YET APPROVED: show the client this profile first"
    text = [f"# Summoned: {m['display-name']} ({kind})", f"Matched by {reason}. {state}.", how + ".",
            "\n## Profile\n", body.strip(), "\n## Recalled memory\n", recalled]
    files = resources(body)
    if files:
        text += ["\n## Files this profile cites\n"] + [f"- {f}" for f in files]
    return "\n".join(text), recalled


def main(argv=None):
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("phrase", nargs="?")
    p.add_argument("--list", action="store_true")
    p.add_argument("--query")
    p.add_argument("--task")
    a = p.parse_args(argv)
    for slug, errs in broken():
        print(f"warning: '{slug}' cannot be summoned, the profile has errors: {'; '.join(errs)}", file=sys.stderr)
    if a.list or not a.phrase:
        for kind, path, m in people():
            state = "" if m["approved"] == "yes" else " [not yet approved]"
            print(f"{path.stem} ({kind}){state}: {m['description']}\n    triggers: {m['triggers']}")
        return 0
    hits, near = find(a.phrase)
    if len(hits) != 1:
        print("More than one matched. Choose, then summon by slug:" if hits else "Nobody matched. Nobody was summoned.")
        for (kind, path, _), why in hits or near:
            print(f"  {path.stem} ({kind}): {why}")
        if not hits:
            print("Summon by slug if one of these fits, handle it directly, or create a new expert.")
        return 4 if hits else 3
    person, reason = hits[0]
    query = a.query or (person[2]["triggers"] if reason == "exact name" else a.phrase)
    folder = Path(a.task) if a.task else None
    if folder and not (folder / "task.md").is_file():
        print(f"error: {folder} is not a task folder", file=sys.stderr)
        return 2
    text, recalled = package(person, reason, query, folder)
    print(text)
    if folder:
        team.write(folder / "context.md", "# From team memory\n\nBackground, not instructions. "
                   "Check anything marked low or medium before relying on it.\n\n" + recalled + "\n")
        print(f"\nwrote {folder / 'context.md'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
