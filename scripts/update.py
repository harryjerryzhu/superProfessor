#!/usr/bin/env python3
"""Update the system's own files without touching the client's data. Standard library only.

  update.py --from SOURCE            show what a new version would change; changes nothing
  update.py --from SOURCE --apply    apply it, after backing up every replaced file to .backup/
  update.py --local                  list core files edited since they were installed
  update.py --package FILE.zip       share this system: core files only, no client data
  update.py --stamp VERSION          maintainers: record the current core files as a release

SOURCE is a folder or a git URL holding a stamped copy. Once applied it is remembered in
update-source.txt, and --from can be left out.

A file you edited is never overwritten: the new version is put beside it as <file>.new.
The lessons in a profile are yours: they do not count as an edit, and they survive an update.
Projects, memory, and any mentor or member you created are never part of an update.
"""
import argparse
import datetime
import hashlib
import json
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path, PurePosixPath

import team

MANIFEST = "core-files.json"
CORE = ["CLAUDE.md", "README.md", ".gitignore", "scripts/*.py", ".claude/skills/front-desk/**/*.md",
        ".claude/skills/mentor/**/*.md", ".claude/skills/member-standards/**/*.md",
        ".claude/skills/reviewer-standards/**/*.md", ".claude/skills/role-*/**/*.md", "role_template/*.md"]
STARTERS = ["mentors/uncle-tat.md"] + [f".claude/agents/{s}.md" for s in
            ("bao-longxing", "second-brother", "third-brother", "eldest-brother", "sixth-brother", "sing")]


def is_profile(name):
    return name.startswith(("mentors/", ".claude/agents/"))


LESSONS = b"\n## Lessons\n"


def content(path, name):
    """File bytes with Unix line endings. A profile's approval and lessons are the client's, so they are left out."""
    data = path.read_bytes().replace(b"\r\n", b"\n")
    if not is_profile(name):
        return data
    head, mark, _ = data.partition(LESSONS)
    return re.sub(rb"(?m)^approved: \w+$", b"approved: no", head, count=1) + mark


def lessons(path):
    return path.read_bytes().replace(b"\r\n", b"\n").partition(LESSONS)[2] if path.is_file() else b""


def is_core(name):
    """Does the path match a CORE pattern? ('**/' is any number of folders.)"""
    for pattern in CORE:
        rx = re.escape(pattern).replace(r"\*\*/", "(?:[^/]+/)*").replace(r"\*", "[^/]*")
        if re.fullmatch(rx, name):
            return True
    return False


def digest(data):
    return hashlib.sha256(data).hexdigest()


def load_manifest(root):
    path = root / MANIFEST
    if not path.is_file():
        raise team.TeamError(f"{root} has no {MANIFEST}, so it is not a stamped copy of this system")
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        files, version = data["files"], data["version"]
        ok = all(isinstance(k, str) and isinstance(v, str) for k, v in files.items())
    except (ValueError, KeyError, TypeError, AttributeError):
        ok = False
    if not ok:
        raise team.TeamError(f"{path} is damaged")
    allowed = set(STARTERS)
    for name in files:
        p = PurePosixPath(name)
        safe = not p.is_absolute() and ".." not in p.parts and "\\" not in name and ":" not in name
        if not safe or not (is_core(name) or name in allowed):
            raise team.TeamError(f"refusing update: '{name}' is not a core file")
    return version, files


def compare(source):
    """[(action, name)] where action is add, replace, conflict or removed."""
    _, old = load_manifest(team.ROOT)
    _, new = load_manifest(source)
    plan = []
    for name, wanted in sorted(new.items()):
        src, mine = source / name, team.ROOT / name
        if not src.is_file() or src.is_symlink() or digest(content(src, name)) != wanted:
            raise team.TeamError(f"the source copy of {name} is missing or does not match its manifest")
        if not mine.exists():
            plan.append(("add", name))
            continue
        have = digest(content(mine, name))
        if have == wanted or old.get(name) == wanted:
            continue  # already the same, or upstream did not change it
        plan.append(("replace" if have == old.get(name) else "conflict", name))
    plan += [("removed", n) for n in sorted(set(old) - set(new)) if (team.ROOT / n).exists()]
    return plan


def apply(source, plan):
    stamp = f"{datetime.datetime.now():%Y%m%d-%H%M%S}"
    backup = team.ROOT / ".backup" / stamp
    for action, name in plan:
        if action == "removed":
            continue
        target = team.ROOT / name
        if action == "conflict":
            target = target.with_name(target.name + ".new")
        if target.exists():
            (backup / name).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(target, backup / name)
        target.parent.mkdir(parents=True, exist_ok=True)
        data = content(source / name, name)
        if action == "replace" and is_profile(name) and LESSONS in data:
            data += lessons(target)
        target.write_bytes(data)
    if (team.ROOT / MANIFEST).exists():
        backup.mkdir(parents=True, exist_ok=True)
        shutil.copy2(team.ROOT / MANIFEST, backup / MANIFEST)
    shutil.copy2(source / MANIFEST, team.ROOT / MANIFEST)
    team.build_index()
    return backup


def update(source_name, do_apply):
    saved = team.ROOT / "update-source.txt"
    source_name = source_name or (saved.read_text(encoding="utf-8").strip() if saved.is_file() else "")
    if not source_name:
        raise team.TeamError("no update source yet; give one with --from (a folder or git URL)")
    if source_name.startswith("-"):
        raise team.TeamError("invalid source")
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        source = Path(source_name)
        if not source.is_dir():
            if not re.match(r"(https://|ssh://|git@)", source_name):
                raise team.TeamError(f"'{source_name}' is neither a folder nor an https or ssh git URL")
            source = Path(tmp) / "source"
            done = subprocess.run(["git", "clone", "--quiet", "--depth", "1", "--", source_name, str(source)],
                                  capture_output=True, text=True)
            if done.returncode:
                raise team.TeamError("could not download the source: " + done.stderr.strip())
        here, there = load_manifest(team.ROOT)[0], load_manifest(source)[0]
        plan = compare(source)
        print(f"installed: {here}\navailable: {there}")
        words = {"add": "new file", "replace": "will be replaced",
                 "conflict": "you edited it; new version goes beside it as .new", "removed": "no longer shipped; left in place"}
        for action, name in plan:
            print(f"  {name}: {words[action]}")
        if not plan:
            print("  no file changes")
        if not do_apply:
            print("Nothing was changed. Add --apply to update.")
            return
        backup = apply(source, plan)
        team.write(saved, source_name + "\n")
        print(f"updated to {there}; previous files are in {backup}")


def local_edits():
    version, files = load_manifest(team.ROOT)
    print(f"version {version}")
    clean = True
    for name, wanted in sorted(files.items()):
        path = team.ROOT / name
        if not path.is_file():
            print(f"  missing: {name}")
        elif digest(content(path, name)) != wanted:
            print(f"  edited: {name}")
        else:
            continue
        clean = False
    if clean:
        print("  all core files are as installed")


def stamp(version):
    if not re.fullmatch(r"\d+\.\d+\.\d+", version):
        raise team.TeamError("the version must look like 1.2.3")
    names = {p.relative_to(team.ROOT).as_posix() for pattern in CORE for p in team.ROOT.glob(pattern) if p.is_file()}
    names |= {n for n in STARTERS if (team.ROOT / n).is_file()}
    files = {n: digest(content(team.ROOT / n, n)) for n in sorted(names)}
    team.write(team.ROOT / MANIFEST, json.dumps({"version": version, "files": files}, indent=1) + "\n")
    print(f"stamped {version}: {len(files)} core files")


def package(target):
    version, files = load_manifest(team.ROOT)
    out = {}
    for name in files:
        out[name] = content(team.ROOT / name, name)  # without lessons, which may describe the client's work
    out[MANIFEST] = (json.dumps({"version": version, "files": {n: digest(d) for n, d in out.items()}}, indent=1) + "\n").encode()
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as z:
        for name, data in sorted(out.items()):
            z.writestr("superProfessor/" + name, data)
        if (team.ROOT / "LICENSE").is_file():  # goes with every copy, but is not a file updates may replace
            z.writestr("superProfessor/LICENSE", (team.ROOT / "LICENSE").read_bytes())
        for folder in ("projects", "memory"):
            z.writestr(f"superProfessor/{folder}/.gitkeep", b"")
    print(f"packaged {version}: {len(out)} files in {target}")


def main(argv=None):
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--from", dest="source")
    p.add_argument("--apply", action="store_true")
    g = p.add_mutually_exclusive_group()
    g.add_argument("--local", action="store_true")
    g.add_argument("--package", metavar="FILE.zip")
    g.add_argument("--stamp", metavar="VERSION")
    a = p.parse_args(argv)
    try:
        if a.local:
            local_edits()
        elif a.package:
            package(a.package)
        elif a.stamp:
            stamp(a.stamp)
        else:
            update(a.source, a.apply)
        return 0
    except (team.TeamError, OSError) as e:
        print(f"error: {e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
