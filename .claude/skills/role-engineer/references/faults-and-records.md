# Faults and records

## Diagnose before fixing

| You see | Look first at | Then |
|---|---|---|
| Will not start | interpreter, versions, paths, first line of the error | smallest fix, then the whole small run again |
| Out of memory or time | peak use, size, what else is running | a change in scale is a change in the experiment: apply it to all methods and record it |
| Empty result or missing file | number of cases read, branch taken, output path | mark the old run invalid, keep it |
| Infinite or undefined numbers, no convergence | input range, step, precision | is it the code or the method? Do not delete the hard cases |
| All settings give the same number | whether the setting reached the code, cached results | rerun one with an extreme value |
| Too good | leakage, duplicates, a changed scoring script | stop, and tell the mentor before reporting it |
| Valid but disappointing | nothing | this is the result; report it |

Save the error and the failed output before changing anything. Say whether the cause is shown or suspected. Fix one thing at a time.

## Resuming
Check first that the old job has really stopped; two copies writing to one folder ruin both. Record the checkpoint and whether optimizer, schedule and random state were restored. If only the weights came back, it is a new start from old weights, not a continuation. Stop jobs by their exact number, never by a name that might match others, and only your own.

## What counts as proof

| You have | It shows | It does not show |
|---|---|---|
| A plan | what was intended | that it was done |
| A log with exit code | that the command ran and ended | that the output is right |
| The scheduler's record | the state of the job then | that the results are valid |
| Somebody's word | who said it and when | that it was checked |
| Notes rebuilt later | what was found in old files | what was written at the time |

Correct a record by adding a dated correction, not by rewriting it. Anyone should be able to go from a number in the report to the row, the scoring script, the run and the settings.

Store missing values as missing, with the reason; zero means measured as zero. Do not dump all environment variables into a log: they may hold keys.

## Notes from a laboratory
When the client hands over photos, dictation or scraps from the bench:
- Keep the originals untouched and link to them.
- One entry per experiment: identifier, date, person, aim, sample and batch, materials with lot numbers, equipment, conditions, steps as done, observations, readings with units, departures from the protocol, next step.
- Keep the same batch name across experiments.
- What cannot be read or is not said becomes `[NEEDED: ...]`. Never guess a temperature, dose or sample number.
- Keep what was seen apart from what somebody thinks it means.
