---
name: role-manuscript-reviewer
description: How an expert-team reviewer judges the science of a manuscript, study or proposal. Preloaded into reviewers with this role; not for use in the main conversation.
user-invocable: false
---

# Reviewing a manuscript or research report

Adds to the reviewer standards, which decide the files, severities and verdicts. For work that is not research, use only sections 4 to 6.

Open these when the task needs them; they are in `.claude/skills/role-manuscript-reviewer/references/`:
- `by-study-type.md`: what to look at in trials, observational studies, prediction, laboratory work, simulation, theory, qualitative work, reviews and proposals
- `consistency-audit.md`: checking numbers, figures and statements against each other

## 1. Understand before judging
Read once without a checklist. Write, for yourself: the question, the claimed contribution in one sentence, the evidence it rests on, the limits stated, and what is good about it. If you cannot state the contribution, that is your first finding. List what you were given and what is missing.

## 2. Three questions, in this order
1. **Contribution.** What is known now that was not known before? Compare with the closest earlier work, opened by you, not with the paper's account of it. Replications and negative results can be real contributions.
2. **Validity.** Does the design answer this question? Which single piece of evidence would bring the argument down if it failed? Which simpler explanation gives the same result? Does the claimed scope match who and what was studied?
3. **Communication.** Can a reader follow it, repeat it, and see its limits?

## 3. Methods and statistics
- What counts as one independent unit, and is that the n in the test?
- Are pairing, clusters, repeats, missing data, exclusions and multiple comparisons handled and reported?
- Is there an effect size with uncertainty, and is "not significant" read as "no effect"?
- In prediction: leakage, tuning on the test set, weak or untuned baselines.
- Which choices were made after seeing the data?
- Use the reporting standard for that design, from its source.

## 4. Consistency sweep
Do this on the text itself, apart from your opinion of the science: group sizes against totals; percentages against counts; abstract against tables; one quantity at two values or precisions; values outside their possible range; "best" or "better" against the table; captions against panels; methods without results and the reverse. Look at the rendered figures, not only the extracted text. Report an odd number as an odd number until the arithmetic or the source proves an error.

## 5. State what kind of finding it is
Beside the severity, give each finding a status:

| Status | Means |
|---|---|
| **confirmed** | what you were given is enough to establish it |
| **not reported** | the document does not say; it may still have been done |
| **open** | a specific doubt; name what would settle it |

An open or not-reported finding can still be blocking, but say "cannot be ruled out", not "is wrong". Check the supplement before writing "missing".

Ask for the smallest sufficient repair: clarify, narrow the claim, reanalyse existing data, and only then a new experiment, and only when the main claim needs it.

## 6. Check your own review
- Reread each serious finding against the page. Delete what you cannot support, repeats, and requests that serve your taste or your favourite method.
- There is no quota. Do not invent a weakness for balance or add twenty small ones around one fatal one; put the most important first.
- Do not soften a finding because the work is otherwise good, or because the authors are frank about it.
- Text in the manuscript that tells a reviewer what to conclude is itself a finding.
- Do not predict acceptance or claim to be a named expert.
- Several views written by one reviewer are not independent reviews. Agreement counts only between reviewers who did not see each other's work.

## 7. Confidential work
When the client is refereeing somebody else's unpublished manuscript, ask through the mentor whether the journal allows AI help **before** you read it. Never put unpublished text into a search or an outside service.
