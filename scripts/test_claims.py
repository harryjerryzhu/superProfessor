"""Run: python scripts/test_claims.py"""
import contextlib
import io
import tempfile
import unittest
import zipfile
from pathlib import Path

import claims

SOURCE = "In 1,530 patients death was 31% at 5 years and 48.2% at 40 years. Survival was 44.8%."


class ClaimsTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name) / "p"
        (self.dir / "final").mkdir(parents=True)
        (self.dir / "tasks/T1-a").mkdir(parents=True)
        self.source("PMID 11111111", SOURCE)

    def run_cmd(self, *args):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            code = claims.main([str(a) for a in args])
        return code, out.getvalue()

    def source(self, ident, text, holds="abstract", name="in.txt"):
        f = self.dir / name
        f.write_text(text, encoding="utf-8")
        return self.run_cmd("save", self.dir / "tasks/T1-a", ident, f, "--holds", holds)

    def check(self, text, rows=None):
        (self.dir / "final/paper.md").write_text(text, encoding="utf-8")
        notes = self.dir / "final/claims.csv"
        notes.unlink(missing_ok=True)
        if rows is not None:
            notes.write_text("words,item,kind,evidence\n" + rows, encoding="utf-8")
        return claims.examine(self.dir)[0]

    def test_numbers(self):
        self.assertEqual(self.check("Of 1,530 patients, 31% died by 5 years and 48% later [PMID 11111111]."), [])
        self.assertEqual(self.check("Event-free survival was 44.8%, so 55.2% had it [PMID 11111111]."), [])
        found = self.check("Of 1,350 patients, 31% died [PMID 11111111].")
        self.assertEqual(len(found), 1)
        self.assertIn("1,350", found[0])
        self.assertIn("77", self.check("| Death | 77% | PMID 11111111 |")[0])

    def test_numbered_references(self):
        refs = "\n\n## References\n\n1. A B. Title. *J*. 2020. PMID: 11111111.\n"
        self.assertEqual(self.check("Death was 31% [1]." + refs), [])
        self.assertIn("[2] is not in the reference list", self.check("Death was 31% [1,2]." + refs)[0])
        self.assertIn("entry 2 is never cited", self.check("Death was 31% [1]." + refs + "2. C D. Other. PMID: 11111111.\n")[0])
        self.assertIn("source: ", self.check("Death was 31% [1]. More here [2]." + refs + "2. C D. Other. PMID: 22222222.\n")[0])

    def test_absence_and_ratio(self):
        cited = " Death was 31% [PMID 11111111]."
        for s in ("No trial has tested this.", "Nobody has tested it.", "It more than doubles by year 40.", "It has never been measured."):
            self.assertEqual(len(self.check(s + cited)), 1, s)
        for s in ("We found no trial that tests this.", "It was a double-blind trial.", "Both halves are rates."):
            self.assertEqual(self.check(s + cited), [], s)

    def test_a_sum_must_bear_out_the_words(self):
        text = "Mortality more than doubles by year 40 [PMID 11111111]."
        row = "Mortality more than doubles,more than doubles,derived,{}\n"
        self.assertIn("is not 'more than doubles'", self.check(text, row.format("48/31 = 1.55"))[0])
        self.assertIn("not 2.4", self.check(text, row.format("48/31 = 2.4"))[0])
        self.assertIn("cannot recalculate", self.check(text, row.format("__import__('os') = 1"))[0])
        self.assertEqual(self.check(text, row.format("65/31 = 2.1")), [])
        for item, got, ok in (("doubled", 2.0, 1), ("doubled", 1.5, 0), ("nearly twice the", 1.8, 1), ("12.5-fold", 12.5, 1),
                              ("three times as", 3.1, 1), ("half as many", .5, 1), ("1,504", 1504, 1), ("51.4", 49.7, 0), ("翻倍", 2, 1)):
            self.assertEqual(bool(ok), claims.fits(item, got), item)

    def test_explanations(self):
        text = "No trial has tested this drug [PMID 11111111]."
        self.assertEqual(self.check(text, 'No trial has tested,No trial,searched,"PubMed 2026-12-01, drug AND trial, 0 hits"\n'), [])
        self.assertIn("too short", self.check(text, "No trial has tested,No trial,searched,yes\n")[0])
        self.assertIn("kind must be", self.check(text, "No trial has tested,No trial,sure,I am quite certain of it\n")[0])
        gone = self.check("All is well [PMID 11111111].", "No trial has tested,No trial,searched,PubMed in December\n")
        self.assertIn("matches nothing", gone[0])

    def test_leftovers(self):
        self.assertIn("MISMATCH", self.check("A table <-- MISMATCH here.")[0])
        self.assertTrue(self.check("TODO: write this part.", "write this part,TODO,checked,it is meant to be here\n"))
        self.assertEqual(self.check("Funding: [NEEDED: grant number].",
                                    "Funding: [NEEDED,[NEEDED: grant number],checked,only the client knows this number\n"), [])
        self.assertEqual(self.check("No trial of this has 3 parts; it doubled."), [])  # cites nothing: only leftovers count

    def test_traces_are_always_removed(self):
        for s in ("Certainly! Here is the revised abstract: death was common.", "I hope this helps.", "Death was common citeturn0search3.",
                  "See https://a.org/x?utm_source=chatgpt.com for more.", "Death was\u200b common.", "As an AI language model, I see this.",
                  "Bao Longxing checked it.", "The data are in tasks/T1-a/output."):
            self.assertIn("trace: ", " ".join(self.check(s)), s)
        self.assertTrue(self.check("I hope this helps.", "I hope this helps,I hope this helps,checked,it is meant to be here\n"))
        refs = "Text.\n\n## References\n\n1. A B. Title. 2020. https://a.org/?utm_source=openai\n"
        self.assertIn("utm_source=openai", " ".join(self.check(refs)))

    def test_saying_that_ai_was_used_is_not_a_trace(self):
        for s in ("An AI system (Claude, made by Anthropic) was used to search the databases and draft the text.",
                  "One reader, an AI system, did all the screening.", "使用了人工智能工具协助起草。"):
            self.assertEqual(self.check(s), [], s)

    def test_wording(self):
        self.assertIn("wording: ", self.check("This paves the way for new drugs.")[0])
        self.assertEqual(self.check('Of 9 papers, 3 say it "paves the way" for others.'), [])
        self.assertEqual(self.check("This is a seamless weld.", "This is a seamless weld,seamless,checked,a technical term for the weld\n"), [])
        self.assertEqual(self.check("One dash — here. Moreover, it held."), [])
        self.assertIn("em-dashes: 5", self.check("It held — again — and again — and again — until it — broke.")[0])

    def test_the_report_to_the_client_may_name_the_team(self):
        (self.dir / "final/report.md").write_text("Uncle Tat, mentor. Bao Longxing checked it.", encoding="utf-8")
        self.assertEqual(self.check("Plain text."), [])

    def test_word_properties(self):
        w = claims.W[1:-1]
        (self.dir / "final/paper.md").write_text("Nothing.", encoding="utf-8")
        with zipfile.ZipFile(self.dir / "final/paper.docx", "w") as z:
            z.writestr("word/document.xml", f'<w:document xmlns:w="{w}"><w:body><w:p><w:r><w:t>It was **bold** here.</w:t></w:r></w:p></w:body></w:document>')
            z.writestr("docProps/core.xml", "<c><creator>python-docx</creator></c>")
        found = " ".join(claims.examine(self.dir)[0])
        self.assertIn("python-docx", found)
        self.assertIn("raw Markdown", found)

    def test_save(self):
        code, out = self.source("PMID 33333333", "Too short", "full text")
        self.assertEqual(code, 2)
        self.assertIn("hardly the body of a paper", out)
        self.assertEqual(self.source("10.1000/Ab(1)", "<p>Rate 12.5&nbsp;%</p>", name="a.html")[0], 0)
        self.assertEqual(self.source("PMID 4444444", "x", name="a.pdf")[0], 2)
        self.assertEqual(self.check("The rate was 12.5% (doi:10.1000/Ab(1))."), [])

    def test_the_fuller_copy_counts(self):
        (self.dir / "tasks/T2-b").mkdir()
        f = self.dir / "full.txt"
        f.write_text("word " * 1300 + "77%", encoding="utf-8")
        self.assertEqual(self.run_cmd("save", self.dir / "tasks/T2-b", "11111111", f, "--holds", "full text")[0], 0)
        self.assertEqual(self.check("It was 77% [PMID 11111111]."), [])

    def test_the_unit_counts(self):
        self.assertIn("there, but not as %", self.check("Death was 5% [PMID 11111111].")[0])
        self.assertIn("there, but not as years", self.check("Followed for 31 years [PMID 11111111].")[0])
        self.assertEqual([u for _, _, u in claims.values("5, 10 and 20 years; 5- and 10-year; 31 to 48%; 12 mice")],
                         ["years"] * 5 + ["%"] * 2 + [""])
        self.source("PMID 22222222", "Three of seven mice; followed for 60 months.")
        self.assertEqual(self.check("In 3 of 7 mice over 5 years [PMID 22222222]."), [])

    def test_a_quote_must_be_in_the_source(self):
        text = "Death was 37% [PMID 11111111]."
        row = "Death was 37%,37,checked,{}\n"
        self.assertIn("copy the source's own words", self.check(text, row.format("it is in Table 2 of the paper"))[0])
        self.assertIn("not in the saved text", self.check(text, row.format("“death was 37% at 9 years”"))[0])
        self.assertEqual(self.check(text, row.format("“death was 31% at 5 years”")), [])

    def test_a_pmid_alone_in_a_table_cell(self):
        self.assertIn("77", self.check("| Study | PMID | Death |\n|---|---|---|\n| A | 11111111 | 77% |\n")[0])
        self.assertEqual(self.check("| Date | Sales |\n|---|---|\n| 20260101 | 77% |\n"), [])

    def test_a_figure_without_a_source(self):
        (self.dir / "final/report.md").write_text("The rate was 0.69, in fact 48.2.", encoding="utf-8")
        found = self.check("Death was 31% [PMID 11111111].")
        self.assertEqual(len(found), 1, found)
        self.assertIn("report.md:1: 0.69", found[0])

    def test_a_short_paper_can_be_whole(self):
        f = self.dir / "s.txt"
        f.write_text("All of it.", encoding="utf-8")
        args = "save", self.dir / "tasks/T1-a", "PMID 7777777", f, "--holds", "full text"
        self.assertEqual([self.run_cmd(*args)[0], self.run_cmd(*args, "--short")[0]], [2, 0])

    def test_sheet(self):
        self.source("PMID 22222222", "A trial that nobody mentioned.")
        (self.dir / "final/paper.md").write_text("Metastasis reached 48% at 40 years [PMID 11111111].", encoding="utf-8")
        out = self.run_cmd("sheet", self.dir)[1]
        self.assertIn("death was 31% at 5 years and 48.2%", out)
        self.assertIn("**22222222**: A trial that nobody mentioned.", out.partition("never cited")[2])

    def test_word_and_slides(self):
        w, a = claims.W[1:-1], claims.A[1:-1]
        p = lambda text, sup="": (f"<w:p><w:r><w:t>{text}</w:t></w:r>" + (f'<w:r><w:rPr><w:vertAlign w:val="superscript"/></w:rPr>'
                                  f"<w:t>{sup}</w:t></w:r>" if sup else "") + "</w:p>")
        body = p("Of 1,350 patients, 31% died.", "1") + p("Area was 5 cm", "2") + p("References") + p("A B. Title. J. 2020. PMID: 11111111.")
        (self.dir / "final/paper.md").write_text("Nothing here.", encoding="utf-8")
        with zipfile.ZipFile(self.dir / "final/paper.docx", "w") as z:
            z.writestr("word/document.xml", f'<w:document xmlns:w="{w}"><w:body>{body}</w:body></w:document>')
        with zipfile.ZipFile(self.dir / "final/talk.pptx", "w") as z:
            z.writestr("ppt/slides/slide1.xml", f'<s xmlns:a="{a}"><a:p><a:r><a:t>Death was 77% (PMID 11111111)</a:t></a:r></a:p></s>')
        found = claims.examine(self.dir)[0]
        self.assertEqual(len(found), 2, found)
        self.assertIn("1,350", found[0])
        self.assertIn("talk.pptx", found[1])

    def test_save_xml(self):
        f = self.dir / "x.xml"
        f.write_text("<S><PubmedArticle><PMID>5555555</PMID><ArticleTitle>T</ArticleTitle><AbstractText>Rate 12%</AbstractText></PubmedArticle>"
                     "<article><front><article-id pub-id-type='pmid'>6666666</article-id></front><body>" + "word " * 1300 + "</body></article></S>",
                     encoding="utf-8")
        bad = self.dir / "bad.xml"
        bad.write_text('<!DOCTYPE x [<!ENTITY a "b">]><x>&a;</x>', encoding="utf-8")
        code, out = self.run_cmd("save-xml", self.dir / "tasks/T1-a", f, bad)
        self.assertEqual(code, 0)
        self.assertIn("abstract: 1, full text: 1", out)
        self.assertIn("skipped bad.xml", out)


if __name__ == "__main__":
    unittest.main()
