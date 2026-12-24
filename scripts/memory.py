#!/usr/bin/env python3
"""The team's long-term memory: one SQLite file, memory/team.db. Standard library only.

  memory.py brief [--by WHO] [--query "terms"]     start of work: client profile, due items, relevant memories
  memory.py recall "terms" [--by WHO] [--kind K] [--project P] [--limit N]
  memory.py add KIND "text" --by WHO [options]     kinds: profile fact decision lesson note todo insight
  memory.py edit ID [--text ...] [options]         correct a memory in place
  memory.py check KIND "text"                      is this already known, or does it contradict something? saves nothing
  memory.py link ID ID / unlink ID ID              recalling one also brings the other
  memory.py done ID                                finish a todo
  memory.py forget ID [ID ...] [--erase]           retire (recoverable), or erase for good
  memory.py restore ID                             undo done, forget or merge for one memory
  memory.py merge ID ID [ID ...] --text "..." --by WHO    fold several into one insight
  memory.py scan                                   what needs tidying, and which groups are ready to merge
  memory.py history [ID] [--limit N]               who changed what, and when
  memory.py export                                 everything active, as Markdown
  memory.py doctor                                 integrity check

WHO is a slug: front-desk, a mentor or a member.

Ranking adds up three things: how well the words match (SQLite FTS5, BM25), how recent the memory is, and
how strongly it is linked to the best matches. Memories recalled together on different days become
linked by themselves; those links fade when unused, links made with 'link' do not.
brief and recall take --no-reinforce, to look without leaving a trace.
"""
import argparse
import datetime
import math
import os
import re
import sqlite3
import sys
from contextlib import closing
from pathlib import Path

ROOT = Path(os.environ.get("TEAM_ROOT") or Path(__file__).resolve().parent.parent)
KINDS = ["profile", "fact", "decision", "lesson", "note", "todo", "insight"]
LEVELS = ["high", "medium", "low"]
FIELDS = ["text", "goal", "why", "outcome", "limits", "source", "verify", "unknowns", "confidence", "people", "tags",
          "project", "due"]
STALE_DAYS = 90
KIND_WEIGHT = {"insight": 1.1, "lesson": 1.05, "decision": 1.05}  # nudges: relevance has to stay in charge
LEVEL_WEIGHT = {"high": 1.05, "medium": 1.0, "low": 0.9}
COLUMNS = {"tags": 5, "people": 5, "limits": 2.5, "goal": 2, "outcome": 1.5, "text": 2, "why": 1, "verify": 1,
           "source": 0.5, "unknowns": 0.5, "project": 1}  # searched, with BM25 weights
W_RECENT, W_LINK = 0.1, 0.2  # added to a word match scored from 0 to 1
SEEDS = 5  # the best matches: they spread to their links, and are what counts as recalled together
HALF_LIFE_DAYS = 30  # of a link made by use
MANUAL_LINK = 3.0  # strength of a link made on purpose; it does not fade below this
MIN_LINK = 1.5  # weaker links are ignored, so being recalled together once proves nothing
MIN_CLUSTER = 3
STOPWORDS = set("a an and are as at be by for from in is it of on or that the this to was we with".split())
CJK = r"\u3040-\u30ff\u3400-\u9fff\uac00-\ud7af"

SCHEMA = """
CREATE TABLE IF NOT EXISTS memory (
  id INTEGER PRIMARY KEY AUTOINCREMENT, kind TEXT NOT NULL, by TEXT NOT NULL, text TEXT NOT NULL,
  why TEXT, outcome TEXT, limits TEXT, source TEXT, verify TEXT, confidence TEXT NOT NULL,
  tags TEXT, project TEXT, due TEXT, status TEXT NOT NULL DEFAULT 'active', merged_into INTEGER,
  created TEXT NOT NULL, last_used TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS link (a INTEGER NOT NULL, b INTEGER NOT NULL, PRIMARY KEY (a, b));
CREATE TABLE IF NOT EXISTS history (at TEXT NOT NULL, action TEXT NOT NULL, id INTEGER NOT NULL, note TEXT);
"""
ADDED = {  # columns newer than the first release; an older store gains them when it is opened
    "memory": {"goal": "TEXT", "unknowns": "TEXT", "people": "TEXT"},
    "link": {"weight": f"REAL NOT NULL DEFAULT {MANUAL_LINK}", "made_by": "TEXT NOT NULL DEFAULT 'hand'", "used": "TEXT"},
    "history": {"by": "TEXT"},
}


class StoreError(Exception):
    pass


def connect():
    folder = ROOT / "memory"
    folder.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(folder / "team.db", timeout=10)
    db.row_factory = sqlite3.Row
    db.executescript(SCHEMA)
    for table, columns in ADDED.items():
        have = {c["name"] for c in db.execute(f"PRAGMA table_info({table})")}
        for name, kind in columns.items():
            if name not in have:
                db.execute(f"ALTER TABLE {table} ADD COLUMN {name} {kind}")
    return db


def today():
    return datetime.date.today().isoformat()


def words(text):
    """English words with light stemming, plus overlapping pairs of CJK characters."""
    text = (text or "").lower()
    out = []
    for w in re.findall(rf"[^\W_{CJK}]+", text):
        if w in STOPWORDS:
            continue
        for end in ("ies", "ing", "ed", "es", "s"):
            if w.endswith(end) and len(w) - len(end) >= 3:
                w = w[: -len(end)] + ("y" if end == "ies" else "")
                break
        out.append(w[:-1] if len(w) > 4 and w.endswith("e") else w)
    for run in re.findall(rf"[{CJK}]+", text):
        out += [run] if len(run) == 1 else [run[i : i + 2] for i in range(len(run) - 1)]
    return out


def note(db, action, mid, text="", by=None):
    db.execute("INSERT INTO history (at, action, id, note, by) VALUES (?,?,?,?,?)",
               (datetime.datetime.now().isoformat(timespec="seconds"), action, mid, text, by))


def get(db, mid):
    row = db.execute("SELECT * FROM memory WHERE id=?", (mid,)).fetchone()
    if not row:
        raise StoreError(f"no memory #{mid}")
    return row


def checked(values):
    """Validate the optional fields that have a fixed form."""
    if values.get("due"):
        try:
            datetime.date.fromisoformat(values["due"])
        except ValueError:
            raise StoreError("--due must be YYYY-MM-DD") from None
    if "text" in values and not (values["text"] or "").strip():
        raise StoreError("the text is empty")
    return values


def match(rows, terms):
    """[(row, 0 to 1)] for rows with any of the terms, best first. The index lives in memory for this one search."""
    if not terms or not rows:
        return []
    names = list(COLUMNS)
    bags = [[" ".join(words(r[c])) for c in names] for r in rows]
    try:
        with closing(sqlite3.connect(":memory:")) as ix:
            ix.execute(f"CREATE VIRTUAL TABLE t USING fts5({', '.join(names)})")
            ix.executemany(f"INSERT INTO t (rowid, {', '.join(names)}) VALUES (?{',?' * len(names)})",
                           [[r["id"], *bag] for r, bag in zip(rows, bags)])
            asked = " OR ".join(f'"{t}"' + ("*" if len(t) >= 4 else "") for t in sorted(terms))
            scores = {i: -s for i, s in ix.execute(  # bm25() is negative, and lower is better
                f"SELECT rowid, bm25(t, {', '.join(map(str, COLUMNS.values()))}) FROM t WHERE t MATCH ?", (asked,))}
    except sqlite3.OperationalError:  # a Python built without FTS5: weigh each term by how rare it is
        docs = [(r, [set(b.split()) for b in bag]) for r, bag in zip(rows, bags)]

        def value(term, bag):
            return max((w for w, have in zip(COLUMNS.values(), bag)
                        if term in have or (len(term) >= 4 and any(x.startswith(term) for x in have))), default=0)

        scores = {r["id"]: 0 for r in rows}
        for t in terms:
            found = {r["id"]: v for r, bag in docs if (v := value(t, bag))}
            for i, v in found.items():
                scores[i] += v * math.log(1 + len(docs) / len(found))
        scores = {i: v for i, v in scores.items() if v}
    best = max(scores.values(), default=0) or 1
    return sorted(((r, scores[r["id"]] / best) for r in rows if r["id"] in scores), key=lambda x: (-x[1], -x[0]["id"]))


def strength(link):
    """How strong a link is today."""
    days = (datetime.date.today() - datetime.date.fromisoformat(link["used"])).days if link["used"] else 0
    now = link["weight"] * 0.5 ** (max(days, 0) / HALF_LIFE_DAYS)
    return max(now, MANUAL_LINK) if link["made_by"] == "hand" else now


def neighbours(db, mid):
    """{id: strength} of what is linked to a memory strongly enough to matter."""
    out = {}
    for l in db.execute("SELECT * FROM link WHERE a=? OR b=?", (mid, mid)):
        if (s := strength(l)) >= MIN_LINK:
            out[l["b"] if l["a"] == mid else l["a"]] = s
    return out


def wire(db, ids):
    """Strengthen the links between memories recalled together, at most once a day for each pair."""
    ids = sorted(set(ids))
    for i, a in enumerate(ids):
        for b in ids[i + 1:]:
            l = db.execute("SELECT * FROM link WHERE a=? AND b=?", (a, b)).fetchone()
            if not l:
                db.execute("INSERT INTO link (a, b, weight, made_by, used) VALUES (?,?,1,'use',?)", (a, b, today()))
            elif l["used"] != today():
                db.execute("UPDATE link SET weight=?, used=? WHERE a=? AND b=?", (strength(l) + 1, today(), a, b))


def search(db, query, by=None, kind=None, project=None, limit=8, touch=True):
    """Ranked matches, then anything linked to them. Returns [(row, reason)]."""
    sql, args = "SELECT * FROM memory WHERE status='active'", []
    for column, value in (("by", by), ("kind", kind), ("project", project)):
        if value:
            sql, args = f"{sql} AND {column}=?", args + [value]
    pool = match(db.execute(sql, args).fetchall(), set(words(query)))[: limit * 3]
    linked = {}  # id: (strength, the match it is linked to)
    for r, _ in pool[:SEEDS]:
        for other, s in neighbours(db, r["id"]).items():
            linked[other] = max(linked.get(other, (0, 0)), (s, r["id"]))
    newest = sorted((r for r, _ in pool), key=lambda r: (r["created"], r["id"]), reverse=True)
    recent = {r["id"]: 1 - n / len(newest) for n, r in enumerate(newest)}

    def value(hit):
        r, words_match = hit
        link = min(linked.get(r["id"], (0, 0))[0] / MANUAL_LINK, 1)
        return ((words_match + W_RECENT * recent[r["id"]] + W_LINK * link)
                * KIND_WEIGHT.get(r["kind"], 1) * LEVEL_WEIGHT[r["confidence"]])

    pool = [r for r, _ in sorted(pool, key=value, reverse=True)]
    found = [(r, "matches") for r in pool[:limit]]
    direct = [r["id"] for r, _ in found]
    for i in sorted(set(linked) - set(direct), key=lambda i: -linked[i][0])[:limit]:
        r = get(db, i)
        if r["status"] in ("active", "merged"):
            found.append((r, f"linked to #{linked[i][1]}"))
    if touch and found:
        db.executemany("UPDATE memory SET last_used=? WHERE id=?", [(today(), r["id"]) for r, _ in found])
        wire(db, direct[:SEEDS])
    return found


def show(row, reason=""):
    head = f"#{row['id']} [{row['kind']}, {row['confidence']}] {row['text']}"
    extra = [f"{k}: {row[k]}" for k in FIELDS if k not in ("text", "confidence") and row[k]]
    extra.append(f"by {row['by']}, {row['created']}" + (f", {reason}" if reason else ""))
    return head + "\n    " + " | ".join(extra)


def overlap(one, two):
    one, two = set(words(one)), set(words(two))
    return len(one & two) / len(one | two) if one and two else 0


def similar(db, text, kind):
    return [r for r in db.execute("SELECT * FROM memory WHERE status='active' AND kind=?", (kind,))
            if overlap(text, r["text"]) >= 0.6]


def warnings(db, text, kind):
    """What to look at before saving this."""
    same = similar(db, text, kind)
    out = [f"warning: similar to #{r['id']}: {r['text']}\n  consider edit, merge, or asking the client which is right" for r in same]
    seen = {r["id"] for r in same}
    if kind in ("profile", "fact", "decision"):
        for r in db.execute("SELECT * FROM memory WHERE status='active' AND confidence='high' AND kind IN ('profile','fact','decision')"):
            if r["id"] not in seen and overlap(text, r["text"]) >= 0.3:
                out.append(f"warning: same subject as #{r['id']}, which is held with high confidence: {r['text']}\n"
                           "  if the two disagree, ask the client before saving")
    return out


def brief_text(db, by=None, query=None, touch=True):
    parts = []
    profile = db.execute("SELECT * FROM memory WHERE status='active' AND kind='profile' ORDER BY id").fetchall()
    due = db.execute("SELECT * FROM memory WHERE status='active' AND due<=? ORDER BY due", (today(),)).fetchall()
    shown = {r["id"] for r in profile + due}
    if profile:
        parts.append("CLIENT PROFILE\n" + "\n".join(show(r) for r in profile))
    if due:
        parts.append("DUE\n" + "\n".join(show(r) for r in due))
    found = [(r, why) for r, why in search(db, query, touch=touch) if r["id"] not in shown] if query else []
    if found:
        parts.append("RELEVANT\n" + "\n".join(show(r, why) for r, why in found))
    else:
        sql, args = "SELECT * FROM memory WHERE status='active' AND kind!='profile'", []
        if by:
            sql, args = sql + " AND by=?", [by]
        recent = [r for r in db.execute(sql + " ORDER BY last_used DESC, id DESC LIMIT 8", args) if r["id"] not in shown]
        if recent:
            parts.append(("NOTHING MATCHED; " if query else "") + "RECENT\n" + "\n".join(show(r) for r in recent))
    return "\n\n".join(parts) or "memory is empty"


def do_add(db, a):
    if not re.fullmatch(r"[a-z0-9]+(-[a-z0-9]+)*", a.by):
        raise StoreError("--by must be a slug, for example front-desk or uncle-tat")
    v = checked({k: getattr(a, k) for k in FIELDS})
    if a.kind == "lesson" and not (v["outcome"] and v["limits"]):
        raise StoreError("a lesson needs --outcome (what happened) and --limits (when it does not apply)")
    if a.kind == "decision" and not v["why"]:
        raise StoreError("a decision needs --why")
    v["confidence"] = v["confidence"] or "medium"
    if v["confidence"] == "low" and not v["verify"]:
        raise StoreError("a low-confidence memory needs --verify (how it could be confirmed)")
    for w in warnings(db, v["text"], a.kind):
        print(w)
    cur = db.execute(
        f"INSERT INTO memory (kind, by, created, last_used, {', '.join(FIELDS)}) VALUES (?,?,?,?{',?' * len(FIELDS)})",
        [a.kind, a.by, today(), today()] + [v[k] for k in FIELDS])
    note(db, "add", cur.lastrowid, by=a.by)
    print(f"saved #{cur.lastrowid}")


def do_edit(db, a):
    old = get(db, a.id)
    v = checked({k: getattr(a, k) for k in FIELDS if getattr(a, k) is not None})
    if not v:
        raise StoreError("nothing to change")
    db.execute(f"UPDATE memory SET {', '.join(k + '=?' for k in v)}, last_used=? WHERE id=?",
               [x or None for x in v.values()] + [today(), a.id])
    note(db, "edit", a.id, "; ".join(f"{k} was: {old[k]}" for k in v), a.by)
    print(show(get(db, a.id)))


def do_link(db, a):
    if a.a == a.b:
        raise StoreError("a memory cannot be linked to itself")
    get(db, a.a), get(db, a.b)
    join(db, a.a, a.b)
    print(f"linked #{a.a} and #{a.b}")


def join(db, a, b):
    """Link two memories on purpose."""
    db.execute("INSERT INTO link (a, b, weight, made_by, used) VALUES (?,?,?,'hand',?) ON CONFLICT (a, b) DO UPDATE SET made_by='hand'",
               (min(a, b), max(a, b), MANUAL_LINK, today()))


def do_unlink(db, a):
    if not db.execute("DELETE FROM link WHERE a=? AND b=?", (min(a.a, a.b), max(a.a, a.b))).rowcount:
        raise StoreError(f"#{a.a} and #{a.b} are not linked")
    print(f"unlinked #{a.a} and #{a.b}")


def do_check(db, a):
    print("\n".join(warnings(db, a.text, a.kind)) or "nothing like it is stored")


def do_history(db, a):
    where, args = ("WHERE id=?", [a.id]) if a.id else ("", [])
    rows = db.execute(f"SELECT * FROM history {where} ORDER BY rowid DESC LIMIT ?", args + [a.limit]).fetchall()
    print("\n".join(f"{h['at']} #{h['id']} {h['action']}" + (f" by {h['by']}" if h["by"] else "")
                    + (f": {h['note']}" if h["note"] else "") for h in rows) or "no history")


def set_status(db, mid, status, by=None):
    get(db, mid)
    db.execute("UPDATE memory SET status=?, merged_into=NULL WHERE id=?", (status, mid))
    note(db, status, mid, by=by)
    print(f"#{mid}: {status}")


def do_forget(db, a):
    for mid in a.ids:
        get(db, mid)
    for mid in a.ids:
        if a.erase:
            db.execute("PRAGMA secure_delete=ON")
            db.execute("DELETE FROM memory WHERE id=?", (mid,))
            db.execute("DELETE FROM link WHERE a=? OR b=?", (mid, mid))
            db.execute("DELETE FROM history WHERE id=?", (mid,))
            print(f"#{mid}: erased")
        else:
            set_status(db, mid, "retired", a.by)


def do_merge(db, a):
    ids = sorted(set(a.ids))
    if len(ids) < 2:
        raise StoreError("merge needs at least two memories")
    rows = [get(db, i) for i in ids]
    if any(r["status"] != "active" for r in rows):
        raise StoreError("only active memories can be merged")
    tags = sorted({t for r in rows for t in re.split(r"[,\s]+", r["tags"] or "") if t} | set((a.tags or "").replace(",", " ").split()))
    level = LEVELS[max(LEVELS.index(r["confidence"]) for r in rows)]  # no surer than the weakest
    checked({"text": a.text})
    cur = db.execute(
        "INSERT INTO memory (kind, by, text, confidence, tags, source, created, last_used) VALUES ('insight',?,?,?,?,?,?,?)",
        (a.by, a.text, level, " ".join(tags), "merged from " + ", ".join(f"#{i}" for i in ids), today(), today()))
    new = cur.lastrowid
    for i in ids:
        db.execute("UPDATE memory SET status='merged', merged_into=? WHERE id=?", (new, i))
        join(db, i, new)
        note(db, "merged", i, f"into #{new}", a.by)
    note(db, "add", new, by=a.by)
    print(f"saved #{new}; the originals stay as evidence behind it")


def clusters(db):
    """Groups of active memories that keep being used together: candidates for one insight."""
    active = {r["id"]: r for r in db.execute("SELECT * FROM memory WHERE status='active' AND kind!='profile'")}
    left, out = set(active), []
    while left:
        group, todo = set(), [left.pop()]
        while todo:
            i = todo.pop()
            group.add(i)
            new = set(neighbours(db, i)) & left
            left -= new
            todo += new
        if len(group) >= MIN_CLUSTER:
            out.append([active[i] for i in sorted(group)])
    return out


def do_scan(db, _):
    cutoff = (datetime.date.today() - datetime.timedelta(days=STALE_DAYS)).isoformat()
    active = "SELECT * FROM memory WHERE status='active' AND "
    groups = [
        ("OVERDUE", db.execute(active + "due<?", (today(),)).fetchall()),
        ("COULD BE CONFIRMED", db.execute(active + "confidence!='high' AND verify IS NOT NULL ORDER BY last_used DESC").fetchall()),
        (f"NOT USED FOR {STALE_DAYS} DAYS", db.execute(active + "kind!='profile' AND last_used<?", (cutoff,)).fetchall()),
    ]
    clean = True
    for title, rows in groups:
        if rows:
            clean = False
            print(title + "\n" + "\n".join(show(r) for r in rows))
    pairs = set()
    for r in db.execute("SELECT * FROM memory WHERE status='active'").fetchall():
        pairs |= {tuple(sorted((r["id"], s["id"]))) for s in similar(db, r["text"], r["kind"]) if s["id"] != r["id"]}
    if pairs:
        clean = False
        print("POSSIBLE DUPLICATES\n" + "\n".join(f"#{x} and #{y}" for x, y in sorted(pairs)))
    for group in clusters(db):
        clean = False
        print("USED TOGETHER: if one sentence can carry these, propose a merge\n" + "\n".join(show(r) for r in group))
    if clean:
        print("nothing to tidy")


def do_export(db, _):
    print("# Team memory")
    for kind in KINDS:
        rows = db.execute("SELECT * FROM memory WHERE status='active' AND kind=? ORDER BY id", (kind,)).fetchall()
        if rows:
            print(f"\n## {kind.capitalize()}\n\n" + "\n".join("- " + show(r).replace("\n    ", "\n  ") for r in rows))


def do_doctor(db, _):
    result = db.execute("PRAGMA integrity_check").fetchone()[0]
    broken = db.execute("SELECT COUNT(*) FROM link WHERE a NOT IN (SELECT id FROM memory) OR b NOT IN (SELECT id FROM memory)").fetchone()[0]
    count = db.execute("SELECT COUNT(*) FROM memory WHERE status='active'").fetchone()[0]
    print(f"integrity: {result}; broken links: {broken}; active memories: {count}")
    return 0 if result == "ok" and not broken else 1


def do_recall(db, a):
    found = search(db, a.query, a.by, a.kind, a.project, a.limit, not a.no_reinforce)
    print("\n".join(show(r, why) for r, why in found) or "nothing found")


def build_parser():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)

    def cmd(name, fn):
        s = sub.add_parser(name)
        s.set_defaults(fn=fn)
        return s

    def fields(s, skip=()):
        for k in FIELDS:
            if k not in skip:
                s.add_argument("--" + k, choices=LEVELS if k == "confidence" else None)

    s = cmd("brief", lambda db, a: print(brief_text(db, a.by, a.query, not a.no_reinforce)))
    s.add_argument("--by")
    s.add_argument("--query")
    s.add_argument("--no-reinforce", action="store_true")
    s = cmd("recall", do_recall)
    s.add_argument("--no-reinforce", action="store_true")
    s.add_argument("query")
    s.add_argument("--by")
    s.add_argument("--kind", choices=KINDS)
    s.add_argument("--project")
    s.add_argument("--limit", type=int, default=8)
    s = cmd("add", do_add)
    s.add_argument("kind", choices=KINDS)
    s.add_argument("text")
    s.add_argument("--by", required=True)
    fields(s, skip=("text",))
    s = cmd("edit", do_edit)
    s.add_argument("id", type=int)
    s.add_argument("--by")
    fields(s)
    s = cmd("check", do_check)
    s.add_argument("kind", choices=KINDS)
    s.add_argument("text")
    for name, fn in (("link", do_link), ("unlink", do_unlink)):
        s = cmd(name, fn)
        s.add_argument("a", type=int)
        s.add_argument("b", type=int)
    for name, status in (("done", "done"), ("restore", "active")):
        s = cmd(name, lambda db, a, status=status: set_status(db, a.id, status, a.by))
        s.add_argument("id", type=int)
        s.add_argument("--by")
    s = cmd("history", do_history)
    s.add_argument("id", type=int, nargs="?")
    s.add_argument("--limit", type=int, default=20)
    s = cmd("forget", do_forget)
    s.add_argument("ids", type=int, nargs="+")
    s.add_argument("--erase", action="store_true")
    s.add_argument("--by")
    s = cmd("merge", do_merge)
    s.add_argument("ids", type=int, nargs="+")
    s.add_argument("--text", required=True)
    s.add_argument("--by", required=True)
    s.add_argument("--tags")
    cmd("scan", do_scan)
    cmd("export", do_export)
    cmd("doctor", do_doctor)
    return p


def main(argv=None):
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")
    a = build_parser().parse_args(argv)
    try:
        with closing(connect()) as db, db:
            return a.fn(db, a) or 0
    except (StoreError, sqlite3.Error) as e:
        print(f"error: {e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
