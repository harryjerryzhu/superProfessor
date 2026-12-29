"""Compare what a deliverable says with the sources it cites. Standard library only.

  claims.py save <task folder> <id> <file> --holds "full text"   keep one source as sources/<id>.txt
  claims.py save-xml <task folder> <file> ...                    keep every paper in PubMed or PMC XML files
  claims.py check <project or file> [--sources FOLDER]           list what needs fixing or explaining
  claims.py sheet <project or file> [--sources FOLDER]           each cited sentence beside its sources' own words

<id> is a PMID, PMC number, NCT number or DOI. --holds says what the file holds, not what you read:
"full text", "abstract" or "record"; add --short when a whole paper has under 1,200 words. It can be .txt, .md, .xml, .html or .json; turn a PDF into text first.

In final/ (.md, .docx, .pptx), 'check' looks at every sentence and table row:
  number     a figure that is in none of the sources cited beside it, or only with another unit;
             where nothing is cited, a decimal that is in no cited source and nowhere else in final/
  absence    "no trial has ...", "the first ...": true only after a search
  ratio      "doubled", "three times": needs the arithmetic
  source     a cited source with no saved text, so nobody can check it
  reference  a citation with no entry in the list, or an entry never cited
  leftover   a draft mark, an unfilled gap, a path on someone's computer; of these only a [NEEDED: ...]
             that the client must fill can be explained instead of removed
  trace      what an AI tool or this team left behind: chat phrases, tool codes, invisible characters, raw
             Markdown in Word, team names, the file's properties. Always removed (see traces.py)
  wording    stock AI phrases and habits: reword, or explain as 'checked' why it is the right word here
A true statement that AI was used is none of these. It stays.

Fix each one, or explain it in final/claims.csv, one row each: words,item,kind,evidence
  words     a few words copied from the sentence, enough to find it
  item      the number or phrase as 'check' prints it, without the hint in brackets; several: 9.1; 13.1
  kind      derived: evidence is the sum, such as  48/31 = 1.55  (recalculated, and compared with
            the words: 1.55 does not make "doubled"); several sums: 100-82 = 18; 100-77 = 23
            searched: where, when and with what query nothing was found
            checked: where it stands and why the check missed it. For a number, copy the source's own words
            between “quotation marks”; they are looked up in the saved text. A table that is missing there: add it

Finding a number in a source does not show that it means the same thing there. That is the reviewer's work,
and 'sheet' is made for it.
"""
import argparse
import ast
import csv
import html
import operator
import re
import sys
import zipfile
from collections import Counter
from math import log
from pathlib import Path
from xml.etree import ElementTree

import traces

NOT_MINE = re.compile(r"review(-\w+)?\.md|response\.md")  # written by or to the reviewer
HOLDS = ("full text", "abstract", "record")
FULL_WORDS = 1200  # fewer words than this is not the body of a paper
MOST_UNUSED = 150
KINDS = ("derived", "searched", "checked")

ID = re.compile(r"\bPMID:?\s*(\d{5,8})|\b(PMC\d{5,9})\b|\b(NCT\d{8})\b|\b(10\.\d{4,9}/(?:\([^\s()]*\)|[^\s\[\](),;*|<>])+)", re.I)
MORE_PMIDS = re.compile(r"\bPMIDs?:?\s*(\d{5,8}(?:\s*(?:,|and|;|&)\s*\d{5,8})+)", re.I)
REF_LINE = re.compile(r"^\s*(?:\[(\d{1,3})\]|(\d{1,3})\.)\s+(.+)")
CITED = re.compile(r"\[(\d{1,3}(?:\s*[-–,;]\s*\d{1,3})*)\](?!\()")
NUMBER = re.compile(r"(?<![\w.,/-])[-−]?\d{1,3}(?:[,\u2009\u202f\u00a0]\d{3})+(?:\.\d+)?|(?<![\w.])\d+(?:[.·]\d+)?")
SKIP = re.compile(  # numbers that are not findings
    r"\b(?:supplementary\s+)?(?:tables?|fig(?:ure|s)?\.?|sections?|chapters?|appendix|box|steps?|items?|phase|stages?|class|grade|types?|"
    r"levels?|versions?|lines?|panels?)\s+[A-Z]?\d+[a-z]?(?:\s*(?:,|and|to|-|–)\s*[A-Z]?\d+[a-z]?)*"
    r"|\b9[059]\s*%\s*(?:CI|CrI|confidence|credible|interval)"
    r"|\b(?:1[89]|20)\d\d\b(?:\s*(?:-|–|to|and|/)\s*(?:1[89]|20)?\d\d\b)?|`[^`]*`|https?://\S+", re.I)
WHAT = r"(?:trial|stud(?:y|ies)|evidence|paper|review|report|publication|cohort|series|author|source|dataset)s?"
ABSENCE = re.compile(
    rf"(?<!found )(?<!find )\b(?:no|not one|none of the)\s+(?:[\w-]+\s+){{0,3}}{WHAT}\b(?! we (?:found|could))(?=[^.]{{0,80}}\b(?:has|have|had|is|are|was|were|\w+s|\w+ed)\b)"
    r"|\b(?:nobody|no one|no-one)\s+(?:has|have|knows)\b|\bha(?:s|ve) never been\b"
    r"|\b(?:has|have|had) not (?:yet )?been (?:studied|tested|measured|reported|examined|shown|validated)\b"
    r"|(?<!found )\bno (?:[\w-]+ ){0,2}(?:therapy|treatment|drug|intervention)s? (?:has|have|is|are|was|were|improves?|works?)\b"
    rf"|\bthe first (?:[\w-]+\s+){{0,2}}{WHAT}\s+(?:to|that)\b|\bthe first to\b|\bthe only (?:[\w-]+\s+){{0,3}}{WHAT}\b(?! we (?:found|could))"
    r"|尚无[^，。]{0,12}|没有(?:任何)?研究|从未(?:被|有)[^，。]{0,8}|首次[^，。]{0,8}|首个[^，。]{0,8}|唯一的[^，。]{0,8}", re.I)
RATIO = re.compile(
    r"\b(?:more than |almost |nearly |about |roughly )?(?:doubl(?:es|ed|ing)|tripl(?:es|ed|ing)|halv(?:ed|ing)|"
    r"(?:twice|(?:two|three|four|five|six|seven|eight|nine|ten|\d+(?:\.\d+)?) times) (?:as|more|less|higher|lower|greater|larger|smaller|the)|"
    r"(?:two|three|four|five|six|seven|eight|nine|ten|twelve|\d+(?:\.\d+)?)-?fold|"
    r"(?:a |one )?(?:quarter|third|half) as (?:much|many))\b(?! times?\b)|翻倍|加倍|减半|[一二三四五六七八九十\d]+倍", re.I)
LEFTOVER = re.compile(
    r"\[NEEDED[^\]]*\]?|\b(?:TODO|TBD|FIXME|XXX)\b|\bMISMATCH\b|\bdraft state\b|\bcheckpoint \d+|\blorem ipsum\b|\[(?:cite|ref|citation needed)\]"
    r"|\b[A-Z]:\\Users\\\S*|(?<!\w)/(?:home|Users)/\w+\S*", re.I)
UNITS = (("%", r"\s*(?:%|per ?cent\b|个?百分)"), ("years", r"[\s-]*(?:years?\b|yrs?\b|年)"), ("months", r"[\s-]*(?:months?\b|mos?\b|个?月)"))
UNIT = re.compile(r"(?:\s*(?:%|-)?\s*(?:,|;|-|–|/|to|and|or)(?:\s*(?:and|or))?\s*\d+(?:[.·]\d+)?)*(?:" + "|".join(f"({u})" for _, u in UNITS) + ")", re.I)
SPELLED = {w: str(n) for n, w in enumerate("one two three four five six seven eight nine ten eleven twelve".split(), 1)}
OPS = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.Div: operator.truediv}


class ClaimError(Exception):
    pass


def file_name(ident):
    """PMID 123 -> 123, a DOI -> 10.1000_abc"""
    ident = re.sub(r"^(?:PMID:?|doi:|https?://(?:dx\.)?doi\.org/)\s*", "", ident.strip(), flags=re.I).rstrip(".")
    return re.sub(r'[\\/:*?"<>|]', "_", ident).lower()[:120]


def identifiers(text):
    out = [next(g for g in m.groups() if g) for m in ID.finditer(text)]
    for m in MORE_PMIDS.finditer(text):
        out += re.findall(r"\d{5,8}", m.group(1))
    return list(dict.fromkeys(file_name(i) for i in out))


def entry_name(entry):
    """A name for a reference that has no PMID, PMC, NCT or DOI: its address, or how the entry begins."""
    url = re.search(r"https?://[^\s)>\]]+", entry)
    return file_name(url.group() if url else " ".join(re.findall(r"\w+", entry)[:8]))[:120]


def plain(text):
    if re.match(r"\s*<", text):
        text = html.unescape(re.sub(r"<[^>]+>", " ", re.sub(r"(?is)<(script|style)\b.*?</\1>", " ", text)))
    return re.sub(r"[ \t]+", " ", text).strip()


def values(text):
    """(as printed, value, unit) of the numbers in a text. In "5, 10 and 20 years" all three are years."""
    for m in NUMBER.finditer(text):
        raw, u = m.group(), UNIT.match(text, m.end())
        yield (raw, re.sub(r"[,\s\u2009\u202f\u00a0−-]", "", raw).replace("·", "."),
               next((name for (name, _), g in zip(UNITS, u.groups()) if g), "") if u else "")


def decimals(v):
    return len(v.partition(".")[2])


def spelled_out(text):
    return re.sub(rf"\b({'|'.join(SPELLED)})\b", lambda m: SPELLED[m.group().lower()], text, flags=re.I)


def numbers_in(text):
    """{value: (most decimals it is printed with, units it is printed with)}"""
    out = {}
    for _, v, u in values(spelled_out(text)):
        places, seen = out.get(float(v), (0, frozenset()))
        out[float(v)] = (max(places, decimals(v)), seen | {u})
    return out


def holds(numbers, v, unit=""):
    """Does a source have this number, in this unit: the same, rounded, 0.448 for 44.8%, or what is left of 100%?"""
    places, want = decimals(v), float(v)

    def has(n, u=unit):
        return n in numbers and (not u or u in numbers[n][1])

    if has(want) or (unit == "years" and has(want * 12, "months")) or (unit == "months" and has(want / 12, "years")):
        return True
    if places and want < 100 and has(round(100 - want, places)):
        return True  # 55.2% with the event where the source prints 44.8% without it
    if unit in ("", "%") and any(abs(n * 100 - want) < 1e-9 or (not unit and abs(n - want * 100) < 1e-9) for n in numbers):
        return True
    return want >= 1 and any(d > places and abs(round(n, places) - want) < 1e-9 and (not unit or unit in us)
                             for n, (d, us) in numbers.items())


def hint(sources, v, unit):
    rest = f"{100 - float(v):.{decimals(v)}f}"
    if unit and any(holds(s[1], v) for s in sources):
        return f" (there, but not as {unit})"
    if 0 < float(v) < 100 and any(holds(s[1], rest, unit) for s in sources):
        return f" (100 - {rest} = {v}?)"
    return ""


class Sources(dict):
    """{id: (what the file holds, its numbers, its text)}, opened only when a text cites them."""

    def __init__(self, folders):
        super().__init__()
        self.files = {}
        for folder in folders:
            for f in folder.glob("*.txt"):
                self.files.setdefault(f.stem, []).append(f)
        self.first = {name: files[0] for name, files in self.files.items()}

    def __contains__(self, ident):
        for f in self.files.pop(ident, []):
            head, _, body = f.read_text(encoding="utf-8", errors="replace").partition("\n\n")
            kind = re.match(r"holds: *(full text|abstract|record)\b", head)
            if not kind or (super().__contains__(ident) and HOLDS.index(self[ident][0]) <= HOLDS.index(kind.group(1))):
                continue  # some other text file, or a fuller copy is known
            self[ident] = (kind.group(1), numbers_in(body), body)
        return super().__contains__(ident)

    def uncited(self, cited, text):
        """[(id, how it begins)] of saved sources the text never cites, those nearest to its subject first."""
        words, out = terms(text), []
        for name in sorted(self.first.keys() - set(cited)):
            head, _, body = self.first[name].read_text(encoding="utf-8", errors="replace").partition("\n\n")
            if head.startswith("holds: "):
                own = terms(body[:3000])
                out.append((-len(own & words) / (len(own) + 20), name, " ".join(body.split())[:200]))
        return [(name, start) for _, name, start in sorted(out)]


W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
A = "{http://schemas.openxmlformats.org/drawingml/2006/main}"


def word_line(p):
    out = ""
    for run in p.iter(W + "r"):
        part = "".join(e.text or "" if e.tag == W + "t" else " " for e in run if e.tag in (W + "t", W + "tab", W + "br"))
        up = run.find(f"{W}rPr/{W}vertAlign")
        if (up is not None and up.get(W + "val") == "superscript" and re.fullmatch(r"\s*\d[\d,;–\- ]*", part)
                and re.search(r"(?:[A-Za-z)]{4}|[.,;:)%])$", out)):
            part = f" [{part.strip(' ,;')}]"  # a raised reference number, not cm2 or 103
        out += part
    return " ".join(out.split())


def document(path):
    """The text of a deliverable, with Word and PowerPoint files turned into simple Markdown."""
    kind = path.suffix.lower()
    if kind not in (".docx", ".pptx"):
        return path.read_text(encoding="utf-8-sig", errors="replace")
    lines = []
    try:
        with zipfile.ZipFile(path) as z:
            if kind == ".docx":
                body = ElementTree.fromstring(z.read("word/document.xml")).find(W + "body")
                for e in body:
                    if e.tag == W + "tbl":
                        lines += ["| " + " | ".join(" ".join(word_line(p) for p in c.iter(W + "p")) for c in row.iter(W + "tc")) + " |"
                                  for row in e.iter(W + "tr")]
                        continue
                    for p in [e] if e.tag == W + "p" else e.iter(W + "p"):
                        style = p.find(f"{W}pPr/{W}pStyle")
                        head = style is not None and re.match(r"(heading|title|\d$)", style.get(W + "val", ""), re.I)
                        text = word_line(p)
                        # a heading typed as an ordinary paragraph still opens the reference list
                        head = head or re.fullmatch(r"(?:\d+\.? )?(references|bibliography|literature cited|参考文献)", text, re.I)
                        lines.append(("# " if head and text else "") + text)
            else:
                number = lambda n: int(re.search(r"\d+", n).group())
                for name in sorted((n for n in z.namelist() if re.fullmatch(r"ppt/slides/slide\d+\.xml", n)), key=number):
                    slide = ElementTree.fromstring(z.read(name))
                    lines.append(f"# Slide {number(name)}")
                    lines += ["".join(t.text or "" for t in p.iter(A + "t")) for p in slide.iter(A + "p")]
    except (KeyError, zipfile.BadZipFile, ElementTree.ParseError) as e:
        raise ClaimError(f"{path.name} cannot be read: {e}")
    return "\n\n".join(lines).replace("|\n\n|", "|\n|")


def units(text):
    """(line number, sentence or table row) without headings, code and the reference list."""
    refs, code, out, held, start = {}, False, [], "", 0

    def flush():
        nonlocal held
        if held:
            # a citation after the full stop still belongs to its sentence
            for part in re.split(r"(?<=[.!?])(?<!al\.)(?<!vs\.)(?<!e\.g\.)(?<!i\.e\.)\**\s+(?=[\"“*]*[A-Z\u4e00-\u9fff])|(?<=[。！？])", held):
                if part.strip():
                    out.append((start, part.strip()))
        held = ""

    in_refs = pmids = False
    for n, line in enumerate(text.splitlines(), 1):
        if line.lstrip().startswith("```"):
            code = not code
        if code or line.lstrip().startswith("```"):
            continue
        if re.match(r"#+ ", line):
            flush()
            in_refs = bool(re.search(r"\b(references|bibliography|literature cited)\b|^#+ (?:\d+\.? )?sources$|参考文献", line, re.I))
            if not in_refs:
                out.append((n, line.lstrip("# ")))
            continue
        ref = REF_LINE.match(line)
        if in_refs:
            if ref:
                refs[int(ref.group(1) or ref.group(2))] = (n, ref.group(3))
            elif re.search(r"\w{3}.*\b(1[89]|20)\d\d\b", line):  # Word numbers the list itself, so the text has no numbers
                refs[max(refs, default=0) + 1] = (n, line.strip())
            continue
        if not line.strip() or line.lstrip().startswith("|") or re.match(r"\s*([-*+]|\d+\.)\s", line):
            flush()
        if line.lstrip().startswith("|"):
            pmids = pmids or bool(re.search("PMID|PubMed", line, re.I))
            if not re.fullmatch(r"[\s|:-]+", line):  # under a PMID heading a number alone in its cell is a citation
                out.append((n, line.strip() if not pmids else re.sub(r"(?<=\|)([\s*]*)(\d{7,8})(?=[\s*]*\|)", r"\1PMID \2", line.strip())))
        else:
            pmids = False
        if line.strip() and not line.lstrip().startswith("|"):
            start = n if not held else start
            held += " " + line.strip() if held else line.strip()
    flush()
    return out, refs


def cited_refs(text):
    out = []
    for m in CITED.finditer(text):
        for part in re.split(r"[,;]", m.group(1)):
            ends = [int(x) for x in re.findall(r"\d+", part)]
            out += range(ends[0], ends[-1] + 1) if len(ends) == 2 and ends[0] < ends[1] else ends
    return out


def bare(sentence):
    return SKIP.sub(" ", CITED.sub(" ", MORE_PMIDS.sub(" ", ID.sub(" ", sentence))))


def cited_parts(text):
    """[(line, sentence, numbers cited, [[identifiers of one source], ...])], the reference list, does it cite anything"""
    parts, refs = units(text)
    ref_ids = {n: identifiers(entry) or [entry_name(entry)] for n, (_, entry) in refs.items()}
    out = []
    for line, s in parts:
        here = cited_refs(s) if refs else []
        out.append((line, s, here, [[i] for i in identifiers(s)] + [ref_ids[n] for n in here if n in refs]))
    return out, refs, bool(refs) or any(groups for *_, groups in out)


def scan(text, sources):
    """Findings as (line, kind, item, sentence), counts for the reader, and the identifiers cited."""
    found, used, cited, missing = [], set(), {}, {}
    parts, refs, scholarly = cited_parts(text)
    count = {"cited sentences": 0, "numbers looked up": 0}
    for line, s, here, groups in parts:
        found += [(line, "leftover", m.group(), s) for m in LEFTOVER.finditer(s)]
        if not scholarly:
            continue
        used.update(here)
        found += [(line, "reference", f"[{n}] is not in the reference list", s) for n in here if n not in refs]
        found += [(line, "absence", " ".join(m.group().split()), s) for m in ABSENCE.finditer(s)]
        found += [(line, "ratio", " ".join(m.group().split()), s) for m in RATIO.finditer(s)]
        texts = []
        for g in groups:
            held = [i for i in g if i in sources]
            texts += [sources[i] for i in held]
            cited[(held or g)[0]] = g
            if not held:
                missing.setdefault(g[0], (line, s))
        if not texts:
            continue
        count["cited sentences"] += 1
        for raw, v, unit in dict.fromkeys(values(bare(s))):
            count["numbers looked up"] += 1
            if not any(holds(t[1], v, unit) for t in texts):
                found.append((line, "number", raw + hint(texts, v, unit), s))
    found += [(line, "source", i, s) for i, (line, s) in missing.items()]
    found += [(line, "reference", f"entry {n} is never cited", entry) for n, (line, entry) in refs.items() if n not in used and used]
    count["sources cited"] = len(cited)
    for level in HOLDS:
        count[f"held as {level}"] = sum(sources[i][0] == level for i in cited if i in sources)
    return found, count, {i for g in cited.values() for i in g}


STOP = set("the and for with that this from were was are has have had not but than which who its their they all one two "
           "between after before during among over into only also more most less other each any can may did does been being by of in on at to is as an or no we it".split())


def terms(text):
    return {w[:7] for w in re.findall(r"[a-z\u4e00-\u9fff][a-z\u4e00-\u9fff-]{2,}", text.lower()) if w not in STOP}


def passages(sentence, body, most=2):
    """The places in a source that are nearest to a sentence: by its numbers, then by its rarer words."""
    chunks = [c for c in re.split(r"(?<=[.;?!。])\s+(?=[A-Z(\[\u4e00-\u9fff])", " ".join(body.split())) if len(c) > 25]
    chunks = [c[i:i + 420] for c in chunks for i in range(0, len(c), 380)]
    want, words = {(v, u) for _, v, u in values(bare(sentence))}, terms(sentence)
    seen = Counter(w for c in chunks for w in terms(c))

    def score(c):
        nums = numbers_in(c)
        return (sum((2 + len(v)) * holds(nums, v, u) for v, u in want)
                + sum(log(1 + len(chunks) / seen[w]) for w in words & terms(c)))

    best = sorted(range(len(chunks)), key=lambda i: -score(chunks[i]))[:most]
    return [chunks[i] for i in sorted(best)]


def compute(node):
    if isinstance(node, ast.Expression):
        return compute(node.body)
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
        return node.value
    if isinstance(node, ast.BinOp) and type(node.op) in OPS:
        return OPS[type(node.op)](compute(node.left), compute(node.right))
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub):
        return -compute(node.operand)
    raise ValueError("only numbers and + - * / ( )")


def flat(text):
    return " ".join(re.sub(r"[\u2010-\u2015−]", "-", text.replace("’", "'").replace("·", ".")).split()).lower()


def explanation_fault(row, kind_found, item, texts):
    kind, evidence = row["kind"].strip().lower(), row["evidence"].strip()
    if kind not in KINDS:
        return f"kind must be one of: {', '.join(KINDS)}"
    if kind == "checked" and kind_found == "number":
        quotes = [flat(q) for q in re.findall(r"[“\"]([^”\"]{8,})[”\"]", evidence)]
        if not quotes:
            return "for a number, copy the source's own words between “quotation marks”"
        if not all(any(q in flat(t) for t in texts) for q in quotes):
            return "those words are not in the saved text of a source cited there"
        return ""
    if kind != "derived":
        return "" if len(evidence) >= 15 else "the evidence is missing or too short to follow"
    results = []
    for part in evidence.replace("−", "-").strip("; ").split(";"):
        left, sign, right = part.rpartition("=")
        try:
            got = compute(ast.parse(re.sub(r"(?<=\d),(?=\d{3})", "", left).strip(), mode="eval"))
            said = right.strip().rstrip("%")
            if not sign or abs(got - float(said)) > 0.5 * 10 ** -decimals(said) + 1e-9:
                return f"the sum gives {got:g}, not {said}"
        except (ValueError, SyntaxError, ZeroDivisionError) as e:
            return f"cannot recalculate '{part.strip()}': {e}"
        results.append(got)
    if not any(fits(item, got) for got in results):
        return f"the sum gives {', '.join(f'{g:g}' for g in results)}, which is not '{item}'"
    return ""


HINT = r" \((?:100 - |there, but|nothing is cited).*\)$"
WORDS = {"doubl": 2, "twice": 2, "翻倍": 2, "加倍": 2, "tripl": 3, "halv": .5, "减半": .5, "half": .5, "third": 1 / 3, "quarter": .25,
         **{w: n for n, w in enumerate(("two", "three", "four", "five", "six", "seven", "eight", "nine", "ten"), 2)}, "twel": 12,
         **{w: n for n, w in enumerate("二三四五六七八九十", 2)}}


def fits(item, got):
    """Does the result of the sum bear out the number or the phrase?"""
    text = item.lower()
    exact = [v for _, v, _ in values(re.sub(r"-?fold|倍", " ", text))]
    if exact and not re.search(r"times|fold|倍", text):
        return abs(float(exact[0]) - got) <= 0.5 * 10 ** -decimals(exact[0]) + 1e-9
    want = float(exact[0]) if exact else next((n for w, n in WORDS.items() if w in text), None)
    if want is None:
        return True
    if "more than" in text:
        return got > want
    if re.search("almost|nearly", text):
        return .85 * want <= got < want
    return abs(got - want) <= .1 * want


def explain(found, path, sources, context):
    """Drop what claims.csv explains; report explanations that do not hold or no longer match anything."""
    if not path.is_file():
        return found, []
    with open(path, encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        if set(reader.fieldnames or ()) < {"words", "item", "kind", "evidence"}:
            raise ClaimError(f"{path}: the first row must be words,item,kind,evidence")
        rows = [{k: v or "" for k, v in r.items() if k} for r in reader]
    squash = lambda t: " ".join(t.lower().replace("pmid", " ").split())
    left, used, faults = [], set(), []
    for f in found:
        line, kind, item, sentence = f
        i = next((i for i, r in enumerate(rows) if len(r["words"].strip()) >= 8 and squash(r["words"]) in squash(sentence)
                  and squash(re.sub(HINT, "", item)) in map(squash, r["item"].split(";"))), None)
        if i is None or (kind == "leftover" and not item.upper().startswith("[NEEDED")) or (kind == "trace" and not item.startswith("team name")):
            left.append(f)
            continue
        used.add(i)
        texts = [sources[k][2] for g in context.get(id(f), ()) for k in g if k in sources]
        fault = explanation_fault(rows[i], kind, re.sub(HINT, "", item), texts)
        if fault:
            faults.append(f"claims.csv row {i + 2} ({item}): {fault}")
    return left, faults + [f"claims.csv row {i + 2} ({r['item']}): matches nothing in the text any more; delete it"
                           for i, r in enumerate(rows) if i not in used]


def deliverables(target, extra=()):
    """(files, sources, the explanations file) for a project folder or a single file."""
    target = Path(target)
    if target.is_file():
        files, folders, notes = [target], [target.parent / "sources"], target.parent / "claims.csv"
    elif (target / "final").is_dir():
        files = sorted(f for kind in ("md", "docx", "pptx") for f in (target / "final").rglob(f"*.{kind}")
                       if not NOT_MINE.fullmatch(f.name) and not f.name.startswith("~$"))
        folders, notes = [target / "sources", *target.glob("tasks/*/sources")], target / "final/claims.csv"
    else:
        raise ClaimError(f"not a project or a file: {target}")
    return files, Sources([*folders, *map(Path, extra)]), notes


def loose_numbers(texts, sources, cited):
    """[(file, line, number, sentence)]: decimals in uncited sentences that no cited source and no cited sentence has."""
    known, loose = [sources[i][1] for i in cited if i in sources], []
    if not known:
        return []
    for f, text in texts.items():
        for line, s, _, groups in cited_parts(text)[0]:
            if groups:
                known.append(numbers_in(s))
            else:
                loose += [(f, line, raw, v, s) for raw, v, _ in dict.fromkeys(values(re.sub(r"^\d+(\.\d+)+\s", "", bare(s)))) if decimals(v)]
    return [(f, line, raw, s) for f, line, raw, v, s in loose if not any(holds(n, v) for n in known)]


def examine(target, extra=()):
    """(problems as text lines, counts)"""
    files, sources, notes = deliverables(target, extra)
    found, total, names, context, cited, texts = [], {}, {}, {}, set(), {}
    for f in files:
        text = texts[f] = document(f)
        got, count, ids = scan(text, sources)
        got += traces.find(f, text, units(text)[0])
        beside = {(line, s): groups for line, s, _, groups in cited_parts(text)[0]}
        names.update({id(g): f.name for g in got})
        context.update({id(g): beside.get((g[0], g[3]), ()) for g in got})
        found += got
        cited |= ids
        for k, v in count.items():
            total[k] = total.get(k, 0) + v
    for f, line, raw, s in loose_numbers(texts, sources, cited):
        g = (line, "number", raw + " (nothing is cited, and no source has it)", s)
        found.append(g)
        names[id(g)], context[id(g)] = f.name, [[i] for i in cited]
    if cited:
        total["saved but never cited"] = len(sources.first.keys() - cited)
    left, faults = explain(found, notes, sources, context)
    order = ("trace", "leftover", "reference", "number", "ratio", "absence", "source", "wording")
    left.sort(key=lambda g: (order.index(g[1]), names[id(g)], g[0]))
    lines = {}
    for g in left:
        line, kind, item, s = g
        lines.setdefault((kind, names[id(g)], line, s), []).append(item)
    return faults + [f"{kind}: {name}:{line}: {'; '.join(items)} | {s[:150]}{'...' if len(s) > 150 else ''}"
                     for (kind, name, line, s), items in lines.items()], total


def sheet(target, extra=()):
    """Every cited sentence beside the nearest words of each source, for whoever judges whether they agree."""
    files, sources, _ = deliverables(target, extra)
    out, cited, whole = [], set(), ""
    for f in files:
        rows, text = [], document(f)
        whole += text
        for line, s, _, groups in cited_parts(text)[0]:
            if not groups or not terms(bare(s)):
                continue
            rows.append(f"### {f.name}:{line}\n\n{s}\n")
            for g in {tuple(g): g for g in groups}.values():
                cited.update(g)
                held = [i for i in g if i in sources]
                if not held:
                    rows.append(f"- **{g[0]}**: no saved text\n")
                    continue
                kind, _, body = min((sources[i] for i in held), key=lambda x: HOLDS.index(x[0]))
                rows.append(f"- **{held[0]}** ({kind}): " + " [...] ".join(passages(s, body)) + "\n")
        out += rows
    if not cited:
        return ""
    unused = [f"- **{name}**: {start}" for name, start in sources.uncited(cited, whole)]
    if len(unused) > MOST_UNUSED:
        unused[MOST_UNUSED:] = [f"- and {len(unused) - MOST_UNUSED} more, further from the subject"]
    return "\n".join([
        "# Claims beside their sources", "",
        "Made by `scripts/claims.py`. Under each cited sentence stand the passages of each source that share most numbers and "
        "words with it. Compare: the same finding, people, period, measure and direction, and no more certainty than the source. "
        "The passages are picked by a rule and may miss the right one; they save you a search, they do not settle a finding.", "",
        *out, "## Saved but never cited", "",
        "Does one of these contradict the text, or answer a numbered request?", "", *(unused or ["- none"]), ""])


def keep(folder, ident, origin, text, kind, short=False):
    words = len(text.split()) + len(re.findall(r"[\u4e00-\u9fff]", text)) // 2
    if kind == "full text" and words < FULL_WORDS and not short:
        raise ClaimError(f"{origin} has {words} words, which is hardly the body of a paper; save it as --holds abstract, "
                         "or add --short if you have seen that this is the whole paper")
    out = folder / "sources" / f"{file_name(ident)}.txt"
    out.parent.mkdir(exist_ok=True)
    before = re.match(r"holds: *(full text|abstract|record)\b", out.read_text(encoding="utf-8")) if out.is_file() else None
    if before and HOLDS.index(before.group(1)) < HOLDS.index(kind):
        return f"{out.name}: kept the {before.group(1)} that was there"
    out.write_text(f"holds: {kind}\nid: {ident}\nfrom: {origin}\n\n{text}\n", encoding="utf-8", newline="\n")
    return f"{out.name}: {words} words, {kind}"


def save(a):
    folder, src = Path(a.folder), Path(a.file)
    if not folder.is_dir():
        raise ClaimError(f"no such folder: {folder}")
    if src.suffix.lower() not in (".txt", ".md", ".xml", ".html", ".htm", ".json"):
        raise ClaimError(f"{src.name}: turn it into .txt first")
    print(keep(folder, a.id, src.name, plain(src.read_text(encoding="utf-8", errors="replace")), a.holds, a.short))


def save_xml(a):
    """PubMed records (efetch) and PMC articles, one text each."""
    folder, count = Path(a.folder), Counter()
    if not folder.is_dir():
        raise ClaimError(f"no such folder: {folder}")
    said = lambda e: " ".join(" ".join(e.itertext()).split()) if e is not None else ""
    for name in a.files:
        raw = Path(name).read_text(encoding="utf-8", errors="replace")
        try:
            if "<!ENTITY" in raw:
                raise ClaimError("it defines entities")
            root = ElementTree.fromstring(re.sub(r"<!DOCTYPE[^>]*>", "", raw, count=1).encode("utf-8"))
        except (ClaimError, ElementTree.ParseError) as e:
            print(f"skipped {Path(name).name}: {e}")
            continue
        for rec in root.iter("PubmedArticle"):
            text = " ".join([said(rec.find(".//ArticleTitle")), *(said(x) for x in rec.iter("AbstractText"))]).strip()
            kind = "abstract" if rec.find(".//AbstractText") is not None else "record"
            keep(folder, rec.findtext(".//PMID"), Path(name).name, text, kind)
            count[kind] += 1
        for art in root.iter("article"):
            ids = {x.get("pub-id-type"): said(x) for x in art.findall("front//article-id")}
            ident = ids.get("pmid") or ids.get("pmcid") or ids.get("pmc") or ids.get("doi")
            ident = f"PMC{ident}" if ident and ident == ids.get("pmc") and ident.isdigit() else ident
            text, body = said(art), art.find("body")
            if not ident:
                continue
            kind = "full text" if body is not None and len(said(body).split()) >= FULL_WORDS else "abstract"
            keep(folder, ident, Path(name).name, text, kind)
            count[kind] += 1
    print(", ".join(f"{k}: {n}" for k, n in count.items()) or "no papers found")


def main(argv=None):
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("save")
    s.add_argument("folder")
    s.add_argument("id")
    s.add_argument("file")
    s.add_argument("--holds", choices=HOLDS, required=True)
    s.add_argument("--short", action="store_true")
    s = sub.add_parser("save-xml")
    s.add_argument("folder")
    s.add_argument("files", nargs="+")
    for name in ("check", "sheet"):
        s = sub.add_parser(name)
        s.add_argument("target")
        s.add_argument("--sources", action="append", default=[])
    a = p.parse_args(argv)
    try:
        if a.cmd in ("save", "save-xml"):
            save(a) if a.cmd == "save" else save_xml(a)
            return 0
        target = Path(a.target)
        if not target.exists():
            target = Path(__file__).resolve().parent.parent / "projects" / a.target
        if a.cmd == "sheet":
            print(sheet(target, a.sources) or "nothing is cited")
            return 0
        lines, count = examine(target, a.sources)
    except (ClaimError, OSError) as e:
        print(f"error: {e}", file=sys.stderr)
        return 2
    print("\n".join(lines))
    print("\n" + ", ".join(f"{k}: {v}" for k, v in count.items()))
    print(f"{len(lines)} to fix or explain" if lines else "nothing to fix or explain")
    return 1 if lines else 0


if __name__ == "__main__":
    sys.exit(main())
