# Choosing and judging a method

These are starting points, not a menu that decides for you. Settle the quantity and the independent unit first.

## Start from the structure

| The data | Start with | Watch for |
|---|---|---|
| Two separate groups, difference in means | Difference with its interval; Welch's method | Extreme values. A rank test answers another question than a difference in means |
| Same units under two conditions | The difference within each unit | Pairs that are not real pairs, lost partners, order effects |
| Clusters, repeats, several levels | Average up to the unit, or a mixed or cluster-aware model | Few clusters; the level at which treatment was assigned |
| Yes/no, counts, rates | Numerators and denominators, risk difference and ratio, a matching regression | Zero events, exposure time, extra spread. An odds ratio is not a risk ratio |
| Time to an event | Survival methods | Why people were censored, competing events, crossing curves |
| Many measurements at once | A stated family of tests and a false discovery rate | Reporting only the ones that won |
| Two prediction models, same cases | Paired comparison on those cases | Whether the claim is about these fitted models or about the way of training them |
| Calculated solutions with no random sampling | Error against a known answer, refinement of the grid or step | Treating numerical error as sampling error |

## What an uncertainty covers
Say what varies: people, sites, tasks, training runs, or simulated draws. An interval covers only that.

- Standard deviation shows spread; standard error shows how precisely a mean is known. Name which one is drawn.
- Folds of a cross-validation share training data, so their spread is not an ordinary standard error.
- Repeating with new seeds does not cover a new sample of people or tasks.
- When resampling, resample the independent units and keep what is inside them together. More resamples do not add data.
- For a Bayesian model state the priors, whether the chains converged, and how far the answer moves under other sensible priors.

## Missing, failed and extreme values
- Compare how much is missing, and why, between the groups. No test proves that values are missing at random; show what happens under a less kind assumption.
- If one method fails more often than another, comparing only the successes flatters it. Report the failure rate beside the result.
- A rule that flags outliers is a reason to look, not to delete. Give the reason, the number removed, whether the rule came first, and the result with them included.

## Several comparisons
Write down every outcome, subgroup, time point and model that was tried, including the ones not reported. Name the main comparison. Correct within the family that supports the claim, or call the rest exploratory. The best of many models needs data that did not help to choose it.

## When there is "no difference"
Set the smallest difference that would matter, then see what the interval still allows:

| The interval | You may say |
|---|---|
| includes useful benefit and real harm | Not enough information |
| rules out the claimed benefit but not harm | That benefit is unlikely here; not that the two are equal |
| lies wholly inside a margin set beforehand | Practically equivalent, for that margin and setting |
| excludes zero but only trivial sizes remain | Detectable, and too small to matter |

Two one-sided tests at 5% correspond to the 90% interval, not the 95%. A margin chosen after seeing the result is exploratory.

## Sample size
State the aim: a precise estimate, a test with given power, or a pilot that checks whether the procedure works. Give the source of the assumed effect and spread, and show a range; one published significant result is usually too optimistic. Allow for clustering and dropout. If the design is unusual, simulate the whole planned analysis, including a case with no effect. If there is no basis for a number, say which quantity must be measured first. Do not calculate power afterwards from the observed effect.

## Notes by field
- **Prediction and machine learning**: the same person, place or near-duplicate must not sit on both sides of a split. Give the baselines equal tuning. Show results per data set before any average. Report calibration as well as ranking when probabilities will be used.
- **Language models as subject or judge**: record model, version, date, prompt and settings. Check a judge model against people, and swap the order of the answers.
- **Omics and imaging**: cells, wells and image tiles belong to a donor or an experiment. If batch and group coincide completely, no correction can separate them; tell the mentor.
- **Observational data**: draw the assumed causes before choosing what to adjust for. Do not adjust for something the exposure itself changes. Align when exposure, eligibility and follow-up start.
- **Simulation**: a finding inside the model is a finding about the model. Vary the assumptions and say which come from data.
- **Speed and cost**: same work and same quality on both sides; count the runs that timed out.
- **Interviews and texts**: how often a code appears is not how common it is in the population. Report the cases that do not fit.
