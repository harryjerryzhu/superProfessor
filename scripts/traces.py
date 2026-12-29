"""Find what AI tools and AI habits leave behind in a finished text. Used by claims.py check. Standard library only.

  trace    residue that is never right in a finished text: chat phrases, tool codes, tracking links, invisible
           characters, raw Markdown in a Word file, team names and folders, the tool's name in the file's properties
  wording  stock phrases, and habits counted over the whole text; reword, or explain in claims.csv if it is the right word

A statement that AI was used is not a trace: it is a fact about the work, and this check never asks to remove it.
"""
import re
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TRACE = re.compile(
    r"\bas an AI (?:language )?(?:model|assistant)\b|\b(?:as of )?my (?:last )?(?:knowledge (?:update|cutoff)|training data)\b"
    r"|\bI (?:cannot|can't|do not|don't) (?:browse|access) (?:the internet|real-time)|\bI hope this helps\b"
    r"|\blet me know if you(?:'d| would)? (?:like|need|want)\b|\bwould you like me to\b"
    r"|^\W*(?:certainly|sure|of course|absolutely)[!,] (?:here|below|I)\b"
    r"|^\W*here(?:'s| is| are) (?:the|a|an|your) (?:\w+ ){0,3}(?:version|draft|rewrite|revision|abstract|paragraph|section)\b(?=[^.]{0,60}:)"
    r"|作为(?:一个|一款)?(?:AI|人工智能)(?:语言)?(?:模型|助手)|希望(?:这|以上)[^。]{0,8}(?:有(?:所)?帮助)"
    r"|:?contentReference\[?\S*|\boai_?cite\S*|\bcite\W?turn\d\S*|\bturn\d+(?:search|view|news|image|fetch)\d+\b|【\d+(?::\d+)?†[^】]*】"
    r"|\bgrok_card\b|</?(?:thinking|antml|function_calls|system-reminder)\b[^>]*>?"
    r"|\butm_source=(?:chatgpt|openai|claude|perplexity|copilot|gemini)[\w.]*"
    r"|\bsandbox:/\S+|\bsuperProfessor\b|\b(?:tasks/T\d|checks/S\d)\S*|\b(?:claims\.csv|brief\.md|plan\.md)\b", re.I)
INVISIBLE = re.compile(r"[\u200b\u2060-\u2064\ufeff\ue200-\ue206\U000e0000-\U000e007f]")
MARKDOWN = re.compile(r"\*\*[^*\s][^*]*\*\*|^# #+ |^#{2,} |`[^`]+`|\]\(https?://")
WORDING = re.compile(
    r"\bdelv(?:e|es|ed|ing)\b|\btapestry\b|\btestament to\b|\b(?:ever-|rapidly )(?:evolving|changing)\b|\bin today's\b"
    r"|\b(?:evolving|changing|complex) landscape\b"
    r"|\b(?:plays?|playing|played) an? (?:\w+ )?(?:crucial|pivotal|vital|key|critical|significant) role\b"
    r"|\bpav(?:es?|ed|ing) the way\b|\bshed(?:s|ding)? (?:new )?light on\b|\bopen(?:s|ing)? (?:up )?new avenues\b"
    r"|\bunderscor(?:e|es|ed|ing) the (?:\w+ )?(?:importance|need|significance|potential|role|necessity)\b"
    r"|\bhighlighting the (?:\w+ )?(?:importance|need|significance|potential)\b"
    r"|\bit is (?:worth|important|crucial) (?:noting|to note)\b|\bof paramount importance\b|\bseamless(?:ly)?\b|\bgroundbreaking\b"
    r"|\bin recent years,[^.]{0,80}\b(?:attention|interest)\b|\bgame-?chang(?:er|ing)\b"
    r"|值得注意的是|不可或缺|日新月异|奠定了?坚实(?:的)?基础|具有(?:重要|深远)的?(?:理论)?意义", re.I)
HABITS = (  # name, pattern, the most that passes per 1,000 words, and never fewer than this many in all
    ("em-dashes", re.compile(r"—"), 2, 4),
    ("sentences opening with Moreover, Furthermore or Additionally", re.compile(r"(?:^|[.!?]\s+)(?:Moreover|Furthermore|Additionally),"), 1, 3),
    ("'not only ... but also'", re.compile(r"\bnot (?:only|just|merely)\b[^.]{0,120}\bbut\b", re.I), .5, 2),
)
QUOTED = re.compile(r"“[^”]*”|\"[^\"]*\"|「[^」]*」")
MAKER = re.compile(r"python-(?:docx|pptx)|\bclaude\b|chatgpt|openai|anthropic|\bgpt-?\d|copilot|gemini|superprofessor", re.I)
TO_THE_CLIENT = "report.md"  # from the team to the client, signed by the mentor; not a manuscript


def team_names():
    """Names of the team's own people that nobody would write by chance: two words or more, or Chinese."""
    out = set()
    for f in [*ROOT.glob(".claude/agents/*.md"), *ROOT.glob("mentors/*.md")]:
        m = re.search(r"^display-name:\s*(.+)$", f.read_text(encoding="utf-8", errors="replace")[:1500], re.M)
        for name in re.split(r"[()（）]", m.group(1)) if m else ():
            if re.search(r"\w\.? \w|[\u4e00-\u9fff]{3}", name):
                out.add(name.strip())
    return out


def words(text):
    return len(re.findall(r"[A-Za-z0-9]+(?:['’-]\w+)*", text)) + len(re.findall(r"[\u4e00-\u9fff]", text)) // 2


def properties(path):
    """What a Word or PowerPoint file says about who made it, and whether comments or tracked changes are left."""
    out = []
    with zipfile.ZipFile(path) as z:
        names = z.namelist()
        for part in ("docProps/core.xml", "docProps/app.xml", "docProps/custom.xml"):
            if part in names:
                text = z.read(part).decode("utf-8", "replace")
                out += [f"'{m}' in the file's properties" for m in dict.fromkeys(MAKER.findall(text))]
        for part in names:
            if re.fullmatch(r"word/comments\w*\.xml|ppt/comments/.+\.xml", part) and re.search(rb"<\w+:(?:comment|cm)\b", z.read(part)):
                out.append("comments are left in the file")
                break
        if "word/document.xml" in names and re.search(rb"<w:(?:ins|del) ", z.read("word/document.xml")):
            out.append("tracked changes are left in the file")
    return out


def find(path, text, sentences):
    """[(line, kind, item, sentence)] for one deliverable; 'sentences' are (line, sentence) without the reference list."""
    path = Path(path)
    if path.name == TO_THE_CLIENT:
        return []
    office, out = path.suffix.lower() in (".docx", ".pptx"), []
    names = sorted(team_names())
    for n, line in enumerate(text.splitlines(), 1):
        shown = " ".join(line.split())
        out += [(n, "trace", m.group().strip(), shown) for m in TRACE.finditer(line)]
        out += [(n, "trace", f"invisible character U+{ord(c):04X}", shown) for c in dict.fromkeys(INVISIBLE.findall(line))]
        out += [(n, "trace", f"team name {name}", shown) for name in names if name in line]
        if office and (m := MARKDOWN.search(line)):
            out.append((n, "trace", f"raw Markdown {m.group().strip()[:30]}", shown))
    if office:
        out += [(0, "trace", item, path.name) for item in properties(path)]
    body = [(n, QUOTED.sub(" ", s)) for n, s in sentences]
    for (n, s), (_, whole) in zip(body, sentences):
        out += [(n, "wording", " ".join(m.group().split()), whole) for m in WORDING.finditer(s)]
    total = words(" ".join(s for _, s in body))
    for name, pattern, rate, least in HABITS:
        hits = [(n, whole) for (n, s), (_, whole) in zip(body, sentences) for _ in pattern.findall(s)]
        if len(hits) >= least and len(hits) > rate * total / 1000:
            out.append((hits[0][0], "wording", f"{name}: {len(hits)} in {total} words", hits[0][1]))
    return out
