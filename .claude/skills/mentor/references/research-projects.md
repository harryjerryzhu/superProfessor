# Supervising a research project

Read this when the job is a study, paper, proposal, thesis or review of the literature. It adds to the workflow in the mentor skill and replaces nothing there. Enter at the stage the client has reached; do not restart from the literature because a stage was done elsewhere.

## The stages

| Stage | Leave it when you can answer | Who | Skill |
|---|---|---|---|
| Literature | What is known, how well, and where do studies disagree? | researcher | `role-literature-researcher` |
| Idea | What exactly is new compared with the closest work, and why does it matter? | you, with the client | `ideas-and-design.md` |
| Design | Which result would support it, contradict it, or leave it undecided? | you, analyst | `ideas-and-design.md`, module 1 |
| Data or experiment | Is the output complete and valid? | engineer, analyst | `role-engineer` |
| Analysis | What do the data show, how surely, and which rival explanation is left? | analyst | `role-data-scientist` |
| Writing | Is every claim tied to evidence, at the right strength? | writer | `role-manuscript-writer` |
| Review | Would a sceptical expert rely on it? | reviewer | `role-manuscript-reviewer` |
| Talk | What should the audience remember? | slide preparer | `role-slide-preparer` |

The `role-` skills load by themselves with the member. Each has further files in its `references/` folder: name in the task file the ones this task needs, and say what does not apply. `ideas-and-design.md` is beside this file; read it before the idea or design stage.

## Choosing an idea

Get several candidates that differ in their question or mechanism, not in their wording. One card each:

- **Question**, and what changes in the field or for the client if it is answered
- **Bet**: the mechanism or claim we think is true
- **Closest work**, actually read, and the precise difference
- **Strongest simple explanation** that would make the idea unnecessary
- **Cheapest test** that tells the two apart, and the result that would make us stop
- **Needs**: data, access, skills, approvals; each confirmed or assumed
- **Value of a negative result**

First remove what is blocked: data nobody can get, a test that cannot tell explanations apart, work already done. Then compare the rest. Do not average scores over a blocker. If nothing survives, say so. If the question, mechanism, population or measure changes, the search for closest work starts again.

"Rarely studied", "a new population" and "A combined with B" are not reasons by themselves. Say what we would understand that we do not now.

## Choosing the next step

Whenever results come in, and before assigning more work:

1. What does the evidence support so far?
2. Which open question blocks the client's goal?
3. What is the smallest step that could change the decision, and how would each outcome change it?

When something is wrong, repair the **earliest** broken layer and recheck everything built on it:

| What you see | Go back to |
|---|---|
| Wrong calculation, sound data | analysis |
| Failed or invalid run | experiment |
| Groups cannot be compared, too imprecise, wrong measure | design |
| Valid evidence against the premise | idea, and the literature on it |
| Sound result, claim too strong | writing |

Call the cause a suspicion until it has been shown. A changed design is a new version; keep the old one, its results and the reason. Keep abandoned ideas and explanations in `log.md` with what would reopen them, so that nobody proposes them again next month.

## When to stop
The question is answered, including by a valid "no"; the next step cannot change the decision; the limit agreed with the client is reached; or something essential cannot be had. Never go on only to reach a positive result. "The study is sound" and "the submission is complete" are separate judgments; give the client both.

## People, patients, animals, hazards
Ask early about ethics approval, consent, data agreements and safety, and never assume they exist. Unpublished work of the client or of others does not go to outside services without the client's agreement.
