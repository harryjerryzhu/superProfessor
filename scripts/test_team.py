"""Run: python scripts/test_team.py"""
import contextlib
import io
import re
import shutil
import tempfile
import unittest
from pathlib import Path

import team

REPO = Path(__file__).resolve().parent.parent
YES = ("--said", "Yes, go ahead")


class TeamTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.addCleanup(setattr, team, "ROOT", team.ROOT)
        team.ROOT = Path(self.tmp.name)
        shutil.copytree(REPO / "mentors", team.ROOT / "mentors")
        shutil.copytree(REPO / ".claude/agents", team.ROOT / ".claude/agents")
        for skill in (REPO / ".claude/skills").glob("role-*"):
            shutil.copytree(skill, team.ROOT / ".claude/skills" / skill.name)
        for f in [*team.ROOT.glob("mentors/*.md"), *team.ROOT.glob(".claude/agents/*.md")]:
            team.set_meta(f, "approved", "no")

    # --- helpers

    def ok(self, *args):
        return self.run_cmd(0, *args)

    def refused(self, why, *args):
        self.assertIn(why, self.run_cmd(2, *args))

    def run_cmd(self, code, *args):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            got = team.main(list(args))
        self.assertEqual(got, code, out.getvalue())
        return out.getvalue().strip()

    def fill(self, path, **under):
        """Write something under headings, given by their first word."""
        text = path.read_text(encoding="utf-8")
        for word, body in under.items():
            head = next(line for line in text.splitlines() if line.startswith(f"## {word}"))
            i = text.rindex(head) + len(head)
            text = text[:i] + "\n" + body + text[i:]
        path.write_text(text, encoding="utf-8")

    def project(self, title="Audit", reviewer="bao-longxing", review="single"):
        """A new project with everyone approved and brief and plan filled in, but the plan not yet approved."""
        d = Path(self.ok("new", title))
        for kind, who in (("mentor", "uncle-tat"), ("reviewer", "bao-longxing"), ("member", "sing"), ("member", "eldest-brother")):
            self.ok("approve", kind, who, *YES)
        team.set_meta(d / "brief.md", "mentor", "uncle-tat")
        team.set_meta(d / "brief.md", "reviewer", reviewer)
        team.set_meta(d / "brief.md", "review", review)
        self.fill(d / "brief.md", Client="Audit it", What="- R1: Say if it is sound\n- C1: No names", Goal="Know if it is sound")
        self.fill(d / "plan.md", Core="Is it sound?", Agreed="A two-page answer", Tasks="T1 serves R1")
        plan = (d / "plan.md").read_text(encoding="utf-8")
        (d / "plan.md").write_text(plan.replace("If the results look like X, then A.", "If it is not sound, say so."), encoding="utf-8")
        return d

    def task(self, d, member="sing", *more):
        folder = Path(self.ok("add-task", d.name, member, "Work", "--serves", "R1", *more))
        self.fill(folder / "task.md", What="Do the work")
        return folder

    def finish(self, d, tid, folder):
        self.ok("set", d.name, tid, "assigned")
        (folder / "report.md").write_text("done", encoding="utf-8")
        (folder / "output/result.txt").write_text("v1", encoding="utf-8")
        self.ok("set", d.name, tid, "submitted")
        self.ok("set", d.name, tid, "accepted")

    def in_review(self):
        d = self.project()
        self.ok("approve", "plan", d.name, *YES)
        folder = self.task(d)
        self.finish(d, "T1", folder)
        (d / "final/report.md").write_text("R1: page 1. C1: no names used.", encoding="utf-8")
        self.ok("set", d.name, "project", "in-review")
        return d, folder

    def check_stage(self, d, tid, verdict="accept"):
        """Open a stage check and have the reviewer finish it."""
        self.ok("stage", d.name, tid)
        path = list(team.stage_checks(d).values())[-1]
        self.fill(path, Coverage="12 of 12", Findings="None", What="All of it")
        if team.meta(path)["follows"]:
            self.fill(path, Each="1. Resolved")
        team.set_meta(path, "verdict", verdict)
        return path

    def review_part(self, d, part, verdict):
        path = d / f"final/review-{part}.md"
        self.fill(path, Coverage="40 of 197", **({"Citations": "All 12 checked"} if part == "sources" else {}))
        self.fill(path, **({"Findings": "1. None"} if team.meta(path)["round"] == "1" else {"Each": "1. Resolved", "New": "None"}))
        team.set_meta(path, "verdict", verdict)

    def review(self, d, verdict, bottom="It holds."):
        path = d / "final/review.md"
        if team.meta(path)["round"] == "1":
            self.fill(path, Scope="All of it", Part="1. None", What="Everything")
        else:
            self.fill(path, Each="1. Resolved", New="None")
        self.fill(path, **{"Part B": bottom})
        team.set_meta(path, "verdict", verdict)

    # --- the ordinary path

    def test_full_project(self):
        d = self.project("Sales: Q4 review")
        p = d.name
        t1 = self.task(d)
        self.refused("not approved the plan", "set", p, "T1", "assigned")
        self.ok("approve", "plan", p, *YES)
        t2 = self.task(d, "eldest-brother", "--needs", "T1")
        self.refused("needs T1", "set", p, "T2", "assigned")
        self.refused("allowed next", "set", p, "T1", "accepted")
        self.ok("set", p, "T1", "assigned")
        self.refused("report.md", "set", p, "T1", "submitted")
        (t1 / "report.md").write_text("done", encoding="utf-8")
        self.ok("set", p, "T1", "submitted")
        self.ok("set", p, "T1", "revise")
        self.ok("set", p, "T1", "submitted")
        self.ok("set", p, "T1", "accepted")
        self.assertIn("T2 is 'draft'", self.run_cmd(1, "check", p))
        self.refused("no independent check", "set", p, "T2", "assigned")
        self.check_stage(d, "T1")
        self.finish(d, "T2", t2)
        self.assertIn("[S1: accept]", self.ok("status", p))
        self.assertIn("ready for the final report", self.ok("check", p))
        self.refused("allowed next: in-review", "set", p, "project", "done", *YES)
        self.refused("final/report.md", "set", p, "project", "in-review")
        (d / "final/report.md").write_text("R1, C1", encoding="utf-8")
        self.ok("set", p, "project", "in-review")
        self.review(d, "accept", "Sound, but the sample is small.")
        self.assertIn("the sample is small", self.ok("check", p))
        self.assertIn("the sample is small", self.ok("set", p, "project", "reviewed"))
        self.refused("--said", "set", p, "project", "done")
        self.ok("set", p, "project", "done", "--said", "Good, thank you")
        self.assertIn("| done |", self.ok("status"))
        log = (d / "log.md").read_text(encoding="utf-8")
        self.assertIn('"Good, thank you"', log)
        self.assertLess(log.index("Reviewer signed off"), log.index("Client approved the finished work"))

    def test_client_is_not_asked_to_approve_unreviewed_work(self):
        d = self.project()
        self.ok("approve", "plan", d.name, *YES)
        folder = self.task(d)
        self.ok("set", d.name, "T1", "assigned")
        (folder / "report.md").write_text("done", encoding="utf-8")
        self.ok("set", d.name, "T1", "submitted")
        self.refused("after the review", "set", d.name, "T1", "accepted", *YES)
        self.ok("set", d.name, "T1", "accepted")
        (d / "final/report.md").write_text("R1, C1", encoding="utf-8")
        for state in ("open", "in-review"):
            self.assertIn(f"| {state} |", self.ok("status", d.name))
            self.refused("allowed next", "set", d.name, "project", "done", *YES)
            if state == "open":
                self.ok("set", d.name, "project", "in-review")
        self.assertNotIn("Client approved the finished work", (d / "log.md").read_text(encoding="utf-8"))

    def test_changes_the_client_asks_for_are_reviewed_again(self):
        d, folder = self.in_review()
        self.review(d, "accept")
        self.ok("set", d.name, "project", "reviewed")
        self.ok("set", d.name, "project", "revising")
        (folder / "output/result.txt").write_text("v2", encoding="utf-8")
        self.refused("allowed next: in-review", "set", d.name, "project", "done", *YES)
        self.ok("set", d.name, "project", "in-review")
        self.refused("the verdict is 'pending'", "set", d.name, "project", "reviewed")

    # --- the agreement

    def test_plan_cannot_be_approved_half_ready(self):
        d = Path(self.ok("new", "x"))
        out = self.run_cmd(2, "approve", "plan", d.name, *YES)
        for missing in ("no mentor", "no reviewer", "nothing under 'Goal'", "nothing under 'Core question'"):
            self.assertIn(missing, out)
        d = self.project("y")
        self.refused("--said", "approve", "plan", d.name)
        team.set_meta(team.ROOT / "mentors/uncle-tat.md", "approved", "no")
        self.refused("not approved mentor", "approve", "plan", d.name, *YES)

    def test_changing_the_agreement_needs_the_client_again(self):
        d = self.project()
        self.ok("approve", "plan", d.name, *YES)
        self.task(d)
        self.fill(d / "plan.md", Core="A different question")
        self.refused("plan.md changed", "set", d.name, "T1", "assigned")
        self.ok("approve", "plan", d.name, *YES)
        self.ok("set", d.name, "T1", "assigned")

    def test_empty_task_cannot_be_assigned(self):
        d = self.project()
        self.ok("approve", "plan", d.name, *YES)
        self.ok("add-task", d.name, "sing", "Vague", "--serves", "R1")
        self.refused("nothing under 'What to do'", "set", d.name, "T1", "assigned")

    # --- nothing the client asked for gets lost

    def test_every_request_must_reach_a_task(self):
        d = self.project()
        brief = d / "brief.md"
        with_two = brief.read_text(encoding="utf-8").replace("- C1:", "- R2: Break it down by age\n- C1:")
        brief.write_text(with_two, encoding="utf-8")
        self.refused("no task serves R2: Break it down by age", "approve", "plan", d.name, *YES)
        self.fill(d / "plan.md", Tasks="T2 serves R2")
        self.ok("approve", "plan", d.name, *YES)
        self.finish(d, "T1", self.task(d))
        self.assertIn("no task serves R2", self.run_cmd(1, "check", d.name))
        (d / "final/report.md").write_text("R1, R2, C1", encoding="utf-8")
        self.refused("no task serves R2", "set", d.name, "project", "in-review")

    def test_requests_that_cannot_be_read_are_not_dropped(self):
        d = self.project()
        brief = d / "brief.md"
        good = brief.read_text(encoding="utf-8")
        for line in ("- R2 by age", "- by age", "- R1: again", "* R2:"):
            brief.write_text(good.replace("- C1:", f"{line}\n- C1:"), encoding="utf-8")
            self.refused(line, "approve", "plan", d.name, *YES)
        brief.write_text(good.replace("- R1: Say if it is sound", "- **R1:** Say if it is sound"), encoding="utf-8")
        self.ok("approve", "plan", d.name, *YES)
        brief.write_text(good.replace("- R1: Say if it is sound\n", ""), encoding="utf-8")
        self.refused("number what the client asked for", "approve", "plan", d.name, *YES)

    def test_changing_a_request_needs_the_client_again(self):
        d = self.project()
        self.ok("approve", "plan", d.name, *YES)
        self.task(d)
        brief = d / "brief.md"
        brief.write_text(brief.read_text(encoding="utf-8").replace("- C1: No names", "- C1: Names are fine"), encoding="utf-8")
        self.refused("the numbered requests in brief.md changed", "set", d.name, "T1", "assigned")

    def test_a_task_carries_the_requests_and_every_constraint(self):
        d = self.project()
        self.ok("approve", "plan", d.name, *YES)
        for bad in ("R9", "C1"):
            self.refused("unknown: " + bad, "add-task", d.name, "sing", "Work", "--serves", bad)
        folder = self.task(d)
        text = (folder / "task.md").read_text(encoding="utf-8")
        self.assertIn("- R1: Say if it is sound\n- C1: No names", text)
        (folder / "task.md").write_text(text.replace("- C1: No names", ""), encoding="utf-8")
        self.refused("does not carry C1 in the client's words: No names", "set", d.name, "T1", "assigned")
        self.fill(Path(self.ok("add-task", d.name, "sing", "Extra")) / "task.md", What="Something nobody asked for\nNo names")
        self.refused("serves no numbered request", "set", d.name, "T2", "assigned")

    def test_final_report_answers_every_request(self):
        d = self.project()
        self.ok("approve", "plan", d.name, *YES)
        self.finish(d, "T1", self.task(d))
        (d / "final/report.md").write_text("R1 is answered; see R10 and C11", encoding="utf-8")
        self.refused("does not say where C1 is answered", "set", d.name, "project", "in-review")

    # --- nothing is built on unchecked work

    def two_stages(self):
        d = self.project()
        self.ok("approve", "plan", d.name, *YES)
        first = self.task(d)
        second = self.task(d, "eldest-brother", "--needs", "T1")
        self.refused("'draft', not accepted", "stage", d.name, "T1")
        self.finish(d, "T1", first)
        return d, first, second

    def test_an_unfinished_stage_check_lets_nothing_through(self):
        d, first, _ = self.two_stages()
        self.assertIn(str(d / "checks/S1.md"), self.ok("stage", d.name, "T1"))
        self.refused("verdict is 'pending'", "set", d.name, "T2", "assigned")
        self.refused("still open", "stage", d.name, "T1")
        team.set_meta(d / "checks/S1.md", "verdict", "accept")
        for part in ("Coverage", "Findings", "What the next stage may rely on"):
            self.refused(f"nothing under '{part}'", "set", d.name, "T2", "assigned")

    def test_a_failed_stage_must_be_answered_and_checked_again(self):
        d, first, _ = self.two_stages()
        self.check_stage(d, "T1", "major-revision")
        self.refused("S1 says 'major-revision'", "set", d.name, "T2", "assigned")
        self.refused("S1-answer.md is missing", "stage", d.name, "T1")  # no shopping for a kinder verdict
        (d / "checks/S1-answer.md").write_text("1. Fixed", encoding="utf-8")
        self.ok("stage", d.name, "T1")
        s2 = d / "checks/S2.md"
        self.fill(s2, Coverage="All", Findings="None", What="All")
        team.set_meta(s2, "verdict", "accept")
        self.refused("nothing under 'Each earlier finding'", "set", d.name, "T2", "assigned")
        self.fill(s2, Each="1. Resolved")
        self.ok("set", d.name, "T2", "assigned")
        self.refused("already accepted T1", "stage", d.name, "T1")

    def test_a_stage_changed_after_its_check_is_unchecked(self):
        d, first, second = self.two_stages()
        self.check_stage(d, "T1")
        self.finish(d, "T2", second)
        self.ok("check", d.name)
        (first / "output/result.txt").write_text("v2", encoding="utf-8")
        self.assertIn("T1 is not what check S1 saw (changed: tasks/T1-sing/output/result.txt)", self.run_cmd(1, "check", d.name))
        self.ok("set", d.name, "T2", "revise")
        self.ok("set", d.name, "T2", "submitted")
        self.refused("not what check S1 saw", "set", d.name, "T2", "accepted")
        self.check_stage(d, "T1")
        self.ok("set", d.name, "T2", "accepted")
        self.ok("check", d.name)

    def test_work_built_on_an_older_version_is_flagged(self):
        d, first, second = self.two_stages()
        self.check_stage(d, "T1")
        self.finish(d, "T2", second)
        (first / "output/result.txt").write_text("v2", encoding="utf-8")
        self.check_stage(d, "T1")
        self.assertIn("T2: accepted on S1, but its inputs have changed since (S2)", self.run_cmd(1, "check", d.name))

    def test_only_the_client_can_skip_a_stage_check(self):
        d, first, _ = self.two_stages()
        self.check_stage(d, "T1", "reject")
        self.refused("--said", "stage", d.name, "T1", "--said", " ")
        self.ok("stage", d.name, "T1", "--said", "Carry on without it")
        self.ok("set", d.name, "T2", "assigned")
        self.assertIn('"Carry on without it"', (d / "log.md").read_text(encoding="utf-8"))
        (first / "output/result.txt").write_text("v2", encoding="utf-8")
        self.assertTrue(team.upstream_problems(d, team.tasks(d), team.tasks(d)["T2"][1]))  # it covered that version only

    # --- the split final review

    def split_review(self):
        d = self.project(review="split")
        team.set_meta(d / "brief.md", "reviewer", self.another_reviewer())
        team.set_meta(d / "brief.md", "checker", "bao-longxing")
        self.ok("approve", "plan", d.name, *YES)
        self.finish(d, "T1", self.task(d))
        (d / "final/report.md").write_text("R1, C1", encoding="utf-8")
        return d, self.ok("set", d.name, "project", "in-review")

    def test_split_review_needs_every_part(self):
        d, out = self.split_review()
        order = [line.split(": ")[0].strip() for line in out.splitlines()[-3:]]
        self.assertEqual(order, ["bao-longxing", "bao-longxing", "mui"])
        self.assertTrue(out.endswith("review.md"))
        self.review(d, "accept")
        self.refused("review-sources.md: the verdict is 'pending'", "set", d.name, "project", "reviewed")
        self.review_part(d, "sources", "accept")
        self.refused("review-numbers.md: the verdict is 'pending'", "set", d.name, "project", "reviewed")
        team.set_meta(d / "final/review-numbers.md", "verdict", "accept")
        self.refused("review-numbers.md has nothing under 'Coverage'", "set", d.name, "project", "reviewed")
        self.review_part(d, "numbers", "accept")
        self.ok("set", d.name, "project", "reviewed")

    def test_every_round_must_check_the_citations(self):
        d, _ = self.split_review()
        sources = d / "final/review-sources.md"
        self.assertNotIn("## Citations", (d / "final/review-numbers.md").read_text(encoding="utf-8"))
        self.review_part(d, "numbers", "accept")
        self.fill(sources, Coverage="All", Findings="None")
        team.set_meta(sources, "verdict", "minor-revision")
        self.review(d, "minor-revision")
        self.assertIn("review-sources.md has nothing under 'Citations against the text'", self.ok("check", d.name))
        self.fill(sources, Citations="All 12 checked")
        self.assertNotIn("Citations against", self.ok("check", d.name))
        self.ok("set", d.name, "project", "revising")
        (d / "final/response.md").write_text("1. Fixed", encoding="utf-8")
        self.ok("set", d.name, "project", "in-review")
        self.fill(sources, Coverage="All", Each="1. Resolved", New="None")
        team.set_meta(sources, "verdict", "accept")
        self.review_part(d, "numbers", "accept")
        self.review(d, "accept")
        self.refused("nothing under 'Citations against the text'", "set", d.name, "project", "reviewed")
        self.fill(sources, Citations="All 14 checked")
        self.ok("set", d.name, "project", "reviewed")

    def test_the_whole_is_no_better_than_its_parts(self):
        d, _ = self.split_review()
        self.review_part(d, "sources", "accept")
        self.review_part(d, "numbers", "major-revision")
        self.review(d, "accept")
        self.refused("cannot be better than its parts", "set", d.name, "project", "reviewed")
        self.ok("set", d.name, "project", "revising")
        self.refused("response.md", "set", d.name, "project", "in-review")
        (d / "final/response.md").write_text("1. Fixed", encoding="utf-8")
        self.ok("set", d.name, "project", "in-review")
        for name in ("review", "review-sources", "review-numbers"):
            m = team.meta(d / f"final/{name}.md")
            self.assertEqual((m["round"], m["verdict"]), ("2", "pending"), name)
        for part in team.PARTS:
            self.review_part(d, part, "accept")
        self.review(d, "accept", "Fixed now.")
        self.ok("set", d.name, "project", "reviewed")

    def test_a_deliverable_named_like_a_review_is_still_frozen(self):
        d, _ = self.split_review()
        self.ok("set", d.name, "project", "revising")
        (d / "final/review-manuscript.md").write_text("v1", encoding="utf-8")
        self.ok("set", d.name, "project", "in-review")
        (d / "final/review-manuscript.md").write_text("v2", encoding="utf-8")
        self.assertEqual(team.changes(d), ["changed: final/review-manuscript.md"])

    def test_the_checker_is_held_to_the_same_rules(self):
        d = self.project()
        team.set_meta(d / "brief.md", "reviewer", self.another_reviewer())
        for slug, why in (("sing", "is a member"), ("uncle-tat", "cannot be the mentor")):
            team.set_meta(d / "brief.md", "checker", slug)
            self.refused(why, "approve", "plan", d.name, *YES)
        team.set_meta(d / "brief.md", "checker", "bao-longxing")
        self.refused("takes no part in the work", "add-task", d.name, "bao-longxing", "Work")
        team.set_meta(d / "brief.md", "review", "quick")
        self.refused("split or single", "approve", "plan", d.name, *YES)
        team.set_meta(d / "brief.md", "review", "split")
        self.ok("approve", "plan", d.name, *YES)
        self.task(d)
        for key, value in (("review", "single"), ("checker", "")):  # no quiet weakening
            old = team.meta(d / "brief.md")[key]
            team.set_meta(d / "brief.md", key, value)
            self.refused(f"agreed to {key} '{old}'", "set", d.name, "T1", "assigned")
            team.set_meta(d / "brief.md", key, old)
        self.ok("set", d.name, "T1", "assigned")

    # --- who may review

    def another_reviewer(self, slug="mui"):
        text = (team.ROOT / ".claude/agents/bao-longxing.md").read_text(encoding="utf-8")
        (team.ROOT / f".claude/agents/{slug}.md").write_text(text.replace("name: bao-longxing", f"name: {slug}", 1), encoding="utf-8")
        self.ok("approve", "reviewer", slug, *YES)
        return slug

    def test_unfit_reviewers_are_refused_before_work_starts(self):
        d = self.project()
        for slug, why in (("", "no reviewer named"), ("nobody", "no reviewer 'nobody'"), ("sing", "is a member"),
                          ("uncle-tat", "cannot be the mentor")):
            team.set_meta(d / "brief.md", "reviewer", slug)
            self.refused(why, "approve", "plan", d.name, *YES)
        team.set_meta(d / "brief.md", "reviewer", "bao-longxing")
        team.set_meta(team.ROOT / ".claude/agents/bao-longxing.md", "approved", "no")
        self.refused("not approved reviewer", "approve", "plan", d.name, *YES)

    def test_nobody_reviews_their_own_work_in_any_order(self):
        d = self.project()
        self.refused("takes no part in the work", "add-task", d.name, "bao-longxing", "Work")
        team.set_meta(d / "brief.md", "reviewer", self.another_reviewer())
        folder = self.task(d, "bao-longxing")  # a commissioned review is ordinary work
        self.ok("approve", "plan", d.name, *YES)
        self.finish(d, "T1", folder)
        (d / "final/report.md").write_text("R1, C1", encoding="utf-8")
        team.set_meta(d / "brief.md", "reviewer", "bao-longxing")  # named after doing the task
        self.refused("cannot review their own work", "set", d.name, "project", "in-review")
        self.refused("cannot review their own work", "approve", "plan", d.name, *YES)
        team.set_meta(d / "brief.md", "reviewer", "mui")
        self.ok("set", d.name, "project", "in-review")

    def test_reviewer_cannot_be_swapped_quietly(self):
        d = self.project()
        self.ok("approve", "plan", d.name, *YES)
        self.finish(d, "T1", self.task(d))
        (d / "final/report.md").write_text("R1, C1", encoding="utf-8")
        team.set_meta(d / "brief.md", "reviewer", self.another_reviewer())
        self.refused("agreed to reviewer 'bao-longxing'", "set", d.name, "project", "in-review")

    def test_tiers_do_not_blur(self):
        self.refused("is a reviewer", "approve", "member", "bao-longxing", *YES)
        self.refused("is a member", "approve", "reviewer", "sing", *YES)

    # --- what counts as a review

    def test_an_empty_review_signs_nothing_off(self):
        d, _ = self.in_review()
        self.refused("the verdict is 'pending'", "set", d.name, "project", "reviewed")
        team.set_meta(d / "final/review.md", "verdict", "accept")
        for part in ("Scope", "Part A", "What was checked", "Part B"):
            self.refused(f"nothing under '{part}'", "set", d.name, "project", "reviewed")
        self.review(d, "looks-fine")
        self.refused("the verdict is 'looks-fine'", "set", d.name, "project", "reviewed")

    def test_what_was_reviewed_is_what_is_delivered(self):
        d, folder = self.in_review()
        p, output = d.name, folder / "output/result.txt"
        self.refused("frozen", "set", p, "T1", "revise")
        self.refused("frozen", "add-task", p, "sing", "More")
        self.review(d, "accept")
        output.write_text("v2", encoding="utf-8")
        self.refused("changed: tasks/T1-sing/output/result.txt", "set", p, "project", "reviewed")
        output.write_text("v1", encoding="utf-8")
        self.ok("set", p, "project", "reviewed")
        (d / "final/report.md").write_text("rewritten", encoding="utf-8")
        (d / "final/extra.md").write_text("x", encoding="utf-8")
        out = self.run_cmd(2, "set", p, "project", "done", *YES)
        self.assertIn("changed: final/report.md", out)
        self.assertIn("added: final/extra.md", out)

    def test_second_round(self):
        d, folder = self.in_review()
        p, review = d.name, d / "final/review.md"
        self.ok("set", p, "project", "revising")  # withdrawn before a verdict: same round
        self.ok("set", p, "project", "in-review")
        self.assertEqual(team.meta(review)["round"], "1")
        self.review(d, "major-revision")
        self.ok("set", p, "project", "revising")
        (folder / "output/result.txt").write_text("v2", encoding="utf-8")
        self.refused("response.md", "set", p, "project", "in-review")
        (d / "final/response.md").write_text("1. Fixed", encoding="utf-8")
        self.ok("set", p, "project", "in-review")
        self.assertEqual((team.meta(review)["round"], team.meta(review)["verdict"]), ("2", "pending"))
        self.assertIn("- changed: tasks/T1-sing/output/result.txt", review.read_text(encoding="utf-8"))
        team.set_meta(review, "verdict", "accept")  # round one's text does not count for round two
        self.refused("nothing under 'Part B'", "set", p, "project", "reviewed")
        full = review.read_text(encoding="utf-8")
        review.write_text(full[: full.rindex("## Part B")], encoding="utf-8")
        self.refused("nothing under 'Part B'", "set", p, "project", "reviewed")
        review.write_text(full, encoding="utf-8")
        self.review(d, "accept", "Fixed now.")
        self.assertTrue(self.ok("set", p, "project", "reviewed").endswith("Fixed now."))

    def test_only_the_client_can_overrule_the_reviewer(self):
        d, _ = self.in_review()
        self.review(d, "major-revision")
        self.refused("--said", "set", d.name, "project", "reviewed")
        self.ok("set", d.name, "project", "reviewed", "--said", "I accept the risk")
        self.ok("set", d.name, "project", "done", *YES)
        self.assertIn("went ahead over 'major-revision'", self.ok("status"))
        self.assertIn('"I accept the risk"', (d / "log.md").read_text(encoding="utf-8"))

    def test_closed_project_can_be_reopened_but_not_closed_unreviewed(self):
        d, _ = self.in_review()
        self.review(d, "accept")
        self.ok("set", d.name, "project", "reviewed")
        self.ok("set", d.name, "project", "done", *YES)
        self.refused("frozen", "add-task", d.name, "sing", "More")
        self.ok("set", d.name, "project", "revising")
        self.refused("allowed next: in-review", "set", d.name, "project", "done", *YES)
        self.ok("set", d.name, "project", "in-review")
        self.assertEqual(team.meta(d / "final/review.md")["round"], "2")

    # --- records and profiles

    def test_shipped_roster_is_valid(self):
        self.ok("roster")

    def test_unfilled_template_cannot_be_approved(self):
        for kind, folder in (("mentor", "mentors"), ("member", ".claude/agents"), ("reviewer", ".claude/agents")):
            src = (REPO / f"role_template/{kind}-template.md").read_text(encoding="utf-8")
            dst = team.ROOT / folder / "mui.md"
            dst.write_text(src, encoding="utf-8")
            self.run_cmd(2, "approve", kind, "mui", *YES)
            body = src.split("-->\n", 1)[1].replace("[slug: lowercase letters, digits, hyphens]", "mui")
            dst.write_text(body, encoding="utf-8")
            self.refused("Placeholder", "approve", kind, "mui", *YES)
        team.set_meta(team.ROOT / ".claude/agents/sing.md", "role", "[exactly one role]")
        self.refused("unfilled 'role'", "approve", "member", "sing", *YES)

    def test_approving_a_person_keeps_the_clients_words(self):
        self.refused("--said", "approve", "member", "sing")
        self.ok("approve", "member", "sing", "--said", "Sing is fine")
        self.assertIn('member sing: "Sing is fine"', (team.ROOT / "memory/approvals.log").read_text(encoding="utf-8"))

    def test_one_damaged_record_does_not_hide_the_others(self):
        good, bad = Path(self.ok("new", "good")), Path(self.ok("new", "bad"))
        (bad / "plan.md").unlink()
        out = self.ok("status")
        self.assertIn(f"{good.name} | open", out)
        self.assertIn(f"{bad.name} | DAMAGED", out)

    def test_records_from_before_the_review_gate_still_work(self):
        d = self.project()
        plan = d / "plan.md"
        plan.write_text(plan.read_text(encoding="utf-8").replace("approved: no", "approved: yes"), encoding="utf-8")
        brief = d / "brief.md"
        brief.write_text(brief.read_text(encoding="utf-8").replace("reviewer: bao-longxing\n", "")
                         .replace("checker:\n", "").replace("review: single\n", "").replace("- R1: Say if it is sound\n- C1: No names", ""), encoding="utf-8")
        self.assertIn("reviewer: none", self.ok("status"))
        team.set_meta(brief, "reviewer", "bao-longxing")
        folder = Path(self.ok("add-task", d.name, "sing", "Work"))
        self.fill(folder / "task.md", What="Do the work")
        self.finish(d, "T1", folder)
        (d / "final/report.md").write_text("r", encoding="utf-8")
        self.ok("set", d.name, "project", "in-review")
        self.review(d, "accept")
        self.ok("set", d.name, "project", "reviewed")

    def test_chinese_title_and_duplicates(self):
        a, b = self.ok("new", "市场分析 报告"), self.ok("new", "市场分析 报告")
        self.assertNotEqual(a, b)
        self.assertIn("市场分析", self.ok("status", Path(a).name))

    def test_bad_input(self):
        self.run_cmd(2, "new", "!!!")
        self.run_cmd(2, "status", "nothing")
        self.run_cmd(2, "approve", "member", "../x", *YES)
        p = Path(self.ok("new", "x")).name
        self.run_cmd(2, "add-task", p, "nobody", "t")
        self.run_cmd(2, "add-task", p, "sing", "t", "--needs", "T9")

    def test_task_ids_sort_numerically(self):
        p = Path(self.ok("new", "many")).name
        for i in range(11):
            self.ok("add-task", p, "sing", f"t{i}")
        self.assertEqual(list(team.tasks(team.find_project(p)))[-1], "T11")

    # --- audit trail, new experts, lessons, debates

    def test_audit_shows_tampering(self):
        d = self.project()
        self.ok("approve", "plan", d.name, *YES)
        out = self.ok("audit")
        self.assertIn("the record is intact", out)
        self.assertIn('member sing: "Yes, go ahead"', out)
        self.assertNotIn("sing is marked approved", out)
        path = team.ROOT / "memory/audit.jsonl"
        whole = path.read_text(encoding="utf-8")
        path.write_text(whole.replace("member sing", "member song"), encoding="utf-8", newline="\n")
        self.assertIn("was changed after it was written", self.run_cmd(1, "audit"))
        lines = whole.splitlines(True)
        path.write_text("".join(lines[:1] + lines[2:]), encoding="utf-8", newline="\n")
        self.assertIn("just before entry 2", self.run_cmd(1, "audit"))

    def test_audit_notes_approvals_without_words_and_changed_profiles(self):
        self.ok("approve", "member", "sing", *YES)
        team.set_meta(team.ROOT / ".claude/agents/eldest-brother.md", "approved", "yes")
        self.ok("learn", "sing", "works", "write the test first", "--when", "fixing a bug")
        out = self.ok("audit")
        self.assertIn("eldest-brother is marked approved, but the client's words are not on record", out)
        self.assertNotIn("sing was changed", out)
        path = team.ROOT / ".claude/agents/sing.md"
        path.write_text(path.read_text(encoding="utf-8").replace("## Domain", "## Domain\nAnything", 1), encoding="utf-8")
        self.assertIn("sing was changed after the client approved it", self.ok("audit"))

    def test_every_role_template_makes_a_profile_that_must_be_filled_in(self):
        shutil.copytree(REPO / "role_template", team.ROOT / "role_template")
        files = {p.name[:-len("-template.md")] for p in (REPO / "role_template").glob("*-template.md")}
        found = {k: team.templates(k) for k in ("mentor", "reviewer", "member")}
        self.assertEqual(files, {n for names in found.values() for n in names})
        for kind, names in found.items():
            self.assertIn(kind, names)
            for name in set(names) - {"member"}:
                slug = f"new-{name}"
                path = Path(self.ok("draft", kind, slug, "--name", slug.upper(), "--template", name).splitlines()[0])
                text = path.read_text(encoding="utf-8")
                skills = text.split("## AI skills\n")[1].split("\n## ")[0]
                self.assertRegex(skills, r"(?m)^- `[a-z:-]+`", name)
                for guide in re.findall(r"`(\.claude/[^`]+\.md)`", text):
                    self.assertTrue((REPO / guide).is_file(), guide)
                self.refused("left from the template", "approve", kind, slug, *YES)
                filled = re.sub(r"\[[^\]\n]+\]", "filled in", text)
                last = filled.replace("## Lessons", "- Methods: [list]\n\n## Lessons", 1)
                path.write_text(last, encoding="utf-8")
                self.refused("Placeholder", "approve", kind, slug, *YES)
                path.write_text(filled, encoding="utf-8")
                self.ok("approve", kind, slug, *YES)
        self.refused("no reviewer template 'data-scientist'", "draft", "reviewer", "x", "--name", "X", "--template", "data-scientist")
        self.refused("no member template '../CLAUDE'", "draft", "member", "x", "--name", "X", "--template", "../CLAUDE")

    def test_every_template_and_profile_shows_how_the_person_thinks_and_works(self):
        own = {"mentor": [f"Module {n}." for n in range(1, 6)] + ["Expert Pushback"],
               "reviewer": ["misconduct", "conflicts of interest", "confidential comments to the editor"],
               "member": [f"\n{n}. **" for n in range(1, 10)] + ["the five steps", "Quality Self-Check List"]}
        shutil.copytree(REPO / "role_template", team.ROOT / "role_template")
        for kind, parts in own.items():
            people = {p.stem: p for p in team.ROOT.glob("mentors/*.md" if kind == "mentor" else ".claude/agents/*.md")
                      if kind == "mentor" or (team.meta(p)["role"] == "reviewer") == (kind == "reviewer")}
            self.assertTrue(people)
            for name, path in {**team.templates(kind), **people}.items():
                text = path.read_text(encoding="utf-8")
                for part in ["\n## Principles\n", "\n## General workflow\n", "\n## Core workflow", "the skill decides"] + parts:
                    self.assertIn(part, text, name)

    def test_every_role_skill_is_complete_and_used(self):
        used = "".join(p.read_text(encoding="utf-8") for p in (REPO / "role_template").glob("*-template.md"))
        folders = sorted((REPO / ".claude/skills").glob("role-*"))
        self.assertTrue(folders)
        for folder in folders:
            text = (folder / "SKILL.md").read_text(encoding="utf-8")
            self.assertTrue(text.startswith(f"---\nname: {folder.name}\ndescription: "), folder.name)
            self.assertIn("\nuser-invocable: false\n---\n", text)
            self.assertIn(f"\n  - {folder.name}\n", used)
            self.assertIn(f"`.claude/skills/{folder.name}/references/", text)
            for guide in (folder / "references").glob("*.md"):
                self.assertIn(f"{guide.name}`", text)  # a file nobody is told about is never read
            for name in re.findall(r"`(?:[^`]*/)?([a-z-]+\.md)`", text):
                known = (folder / "references" / name).is_file() or f"`output/{name}`" in text
                self.assertTrue(known, f"{folder.name} names {name}")

    def test_a_missing_role_skill_is_reported(self):
        self.ok("approve", "member", "sing", *YES)
        shutil.rmtree(team.ROOT / ".claude/skills/role-engineer")
        self.refused("role-engineer", "approve", "member", "sing", *YES)

    def test_a_role_without_a_template_gets_one_first(self):
        shutil.copytree(REPO / "role_template", team.ROOT / "role_template")
        self.assertIn("data-scientist | data analyst", self.ok("templates", "member"))
        self.refused("--template", "draft", "member", "mui", "--name", "Mui")
        self.refused("--template", "draft", "reviewer", "mui", "--name", "Mui")
        self.refused("new-template member", "draft", "member", "mui", "--name", "Mui", "--template", "member")
        self.ok("draft", "mentor", "dr-a", "--name", "Dr A")  # only one to choose from
        self.refused("already there", "new-template", "member", "engineer", "--role", "builder")
        self.refused("already for the role", "new-template", "member", "analyst", "--role", "Data analyst")
        self.refused("not a valid name", "new-template", "member", "../x", "--role", "x")
        for kind, name in (("member", "survey-designer"), ("reviewer", "code-reviewer"), ("mentor", "law-mentor")):
            path = Path(self.ok("new-template", kind, name, "--role", name.replace("-", " ")).splitlines()[0])
            self.assertIn("NOT FINISHED", self.ok("templates", kind))
            self.refused("not finished", "draft", kind, f"a-{name}", "--name", name.upper(), "--template", name)
            text = path.read_text(encoding="utf-8")
            self.assertEqual(text.count(team.CRAFT), 4 if kind == "member" else 3, name)
            path.write_text(re.sub(r"\{\{craft:.*?\}\}", "does it well", text), encoding="utf-8")
            made = Path(self.ok("draft", kind, f"a-{name}", "--name", name.upper(), "--template", name).splitlines()[0])
            self.refused("left from the template", "approve", kind, f"a-{name}", *YES)
            made.write_text(re.sub(r"\[[^\]\n]+\]", "filled in", made.read_text(encoding="utf-8")), encoding="utf-8")
            self.ok("approve", kind, f"a-{name}", *YES)
        self.assertEqual(team.meta(team.ROOT / ".claude/agents/a-survey-designer.md")["role"], "survey designer")
        self.refused("--template", "draft", "mentor", "dr-b", "--name", "Dr B")  # two now, so choose

    def test_draft_starts_from_the_template(self):
        shutil.copytree(REPO / "role_template", team.ROOT / "role_template")
        for kind, slug, which in (("mentor", "dr-a", "mentor"), ("reviewer", "dr-b", "reviewer"), ("member", "dr-c", "engineer")):
            path = Path(self.ok("draft", kind, slug, "--name", slug.upper(), "--template", which).splitlines()[0])
            self.assertTrue(path.read_text(encoding="utf-8").startswith("---\n"), kind)
            self.assertEqual(team.meta(path)["name"], slug)
            self.assertEqual(team.meta(path)["approved"], "no")
            self.refused("unfilled", "approve", kind, slug, *YES)
        self.refused("taken", "draft", "member", "sing", "--name", "Other")
        self.refused("taken", "draft", "mentor", "other", "--name", "Sing (阿星)")
        self.refused("not a valid slug", "draft", "member", "../x", "--name", "X")

    def test_learn_files_lessons_by_kind(self):
        for kind, what in (("works", "ask first"), ("avoid", "guessing"), ("works", "test twice")):
            self.ok("learn", "uncle-tat", kind, what, "--when", "starting")
        text = (team.ROOT / "mentors/uncle-tat.md").read_text(encoding="utf-8")
        works, avoid = text.split("### What works")[1].split("### What to avoid")
        self.assertIn("ask first", works)
        self.assertIn("test twice", works)
        self.assertIn("- When starting: guessing", avoid)
        self.refused("already there", "learn", "uncle-tat", "avoid", "Guessing", "--when", "ever")
        self.refused("too long", "learn", "uncle-tat", "works", "x" * 500, "--when", "ever")
        self.refused("nobody", "learn", "ghost", "works", "x", "--when", "ever")

    def test_shared_triggers_are_reported(self):
        self.assertNotIn("warning", self.ok("roster"))
        path = team.ROOT / ".claude/agents/sing.md"
        team.set_meta(path, "triggers", team.meta(path)["triggers"] + ", statistics")
        self.assertIn("'statistics' is a trigger of", self.ok("roster"))

    def test_debate_needs_approved_voices_and_a_full_record(self):
        self.refused("two to four", "debate", "Build or buy?", "--voices", "sing")
        self.refused("has not approved 'sing'", "debate", "Build or buy?", "--voices", "sing,eldest-brother")
        d = self.project()
        self.refused("come to it cold", "debate", "Q?", "--voices", "sing,bao-longxing", "--project", d.name)
        path = Path(self.ok("debate", "Build or buy?", "--voices", "sing,eldest-brother", "--project", d.name))
        self.assertEqual(path.parent, d / "debates")
        self.refused("nothing under 'Criteria'", "decide", str(path), *YES)
        self.fill(path, **{w: "text" for w in ("Criteria", "Options", "Cross-examination", "Agreed", "Disputed",
                                               "Trade-offs", "Recommendation", "Dissent")})
        text = path.read_text(encoding="utf-8")
        path.write_text(text.replace("### Sing (阿星)\n", "### Sing (阿星)\nBuild.\n"), encoding="utf-8")
        self.refused("no opening position from Eldest Brother", "decide", str(path), *YES)
        text = path.read_text(encoding="utf-8")
        path.write_text(text.replace("### Eldest Brother (大师兄)\n", "### Eldest Brother (大师兄)\nBuy.\n"), encoding="utf-8")
        self.refused("quote what they wrote", "decide", str(path))
        self.ok("decide", str(path), *YES)
        self.assertIn('"Yes, go ahead"', path.read_text(encoding="utf-8"))
        self.refused("already decided", "decide", str(path), *YES)
        self.ok("status")
        alone = Path(self.ok("debate", "Build or buy?", "--voices", "sing,eldest-brother"))
        self.assertEqual(alone.parent, team.ROOT / "projects/debates")
        self.ok("status")

    def test_the_plan_says_what_each_result_would_mean(self):
        d = self.project()
        plan = d / "plan.md"
        plan.write_text(plan.read_text(encoding="utf-8").replace("If it is not sound, say so.", "If the results look like X, then A."),
                        encoding="utf-8")
        self.refused("Decision tree", "approve", "plan", d.name, *YES)

    def test_open_findings_of_a_passed_check_are_answered_before_review(self):
        d = self.project()
        self.ok("approve", "plan", d.name, *YES)
        self.finish(d, "T1", self.task(d))
        path = self.check_stage(d, "T1")
        text = path.read_text(encoding="utf-8")
        (d / "final/report.md").write_text("R1: page 1. C1: no names used.", encoding="utf-8")
        self.ok("check", d.name)
        path.write_text(text.replace("\nNone", "\n1. The total is doubtful"), encoding="utf-8")
        self.refused("S1-answer.md is missing", "set", d.name, "project", "in-review")
        self.assertIn("S1-answer.md is missing", self.run_cmd(1, "check", d.name))
        (d / "checks/S1-answer.md").write_text("1. Removed the total.", encoding="utf-8")
        self.ok("set", d.name, "project", "in-review")

    def test_review_waits_until_the_text_agrees_with_its_sources(self):
        d = self.project()
        self.ok("approve", "plan", d.name, *YES)
        folder = self.task(d)
        self.finish(d, "T1", folder)
        (folder / "sources").mkdir()
        (folder / "sources/11111111.txt").write_text("holds: abstract\nid: 11111111\n\nDeath was 31% in the treated group.", encoding="utf-8")
        report = d / "final/report.md"
        report.write_text("R1 and C1: death was 37% [PMID 11111111].", encoding="utf-8")
        self.refused("number: report.md:1: 37", "set", d.name, "project", "in-review")
        self.assertIn("not ready for review", self.run_cmd(1, "check", d.name))
        self.assertFalse((d / "final/review.md").exists())
        report.write_text("R1 and C1: death was 31% [PMID 11111111].", encoding="utf-8")
        self.assertIn("claims-sheet.md", self.ok("set", d.name, "project", "in-review"))
        self.assertIn("in the treated group", (d / "checks/claims-sheet.md").read_text(encoding="utf-8"))
        self.assertEqual(team.changes(d), [])


if __name__ == "__main__":
    unittest.main()
