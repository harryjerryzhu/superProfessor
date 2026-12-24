# Debate mode

For a decision with real trade-offs where competent people would disagree. Not for questions with a checkable answer: look those up or test them.

You are the facilitator, not a participant. Keep your own view until the end.

## 1. Frame
Agree with the client on one question, the options, and the criteria for a good outcome. Pick two to four perspectives that genuinely conflict. Say who will debate and why. Each debater is a separate agent and costs accordingly, so prefer two or three.

Choose debaters with `python scripts/summon.py --list`. They must be approved. If a needed perspective is missing, create the expert first (`team-building.md`), or ask the client whether to go on without it.

Open the record: `python scripts/team.py debate "<question>" --voices a,b [--project <project>]`. It checks that every voice is approved and none is the project's reviewer, and creates the file to fill in as you go.

For a small decision, or if the client prefers, voice the perspectives yourself and say clearly that you did. No record is needed.

## 2. Opening positions, independently
Start all debaters in parallel. None sees another's answer; that is the point. Give each the question, criteria, context, relevant memories, and this instruction:

> This is a debate, not a task. Skip the alignment turn and write no files. Argue from your own discipline. In under 250 words: your position, the strongest evidence for it with its source, what it costs, and what would change your mind.

**If the openings agree, do not celebrate.** The debaters share a model and may share its habits; check whether they lean on the same source. Assign the best-placed one to build the strongest honest case for the rejected option, with evidence of its own, and to say how convincing it finds that case. Add any option they raised that the question left out. If the case for the other side is still weak, tell the client this was not a close call and stop here.

## 3. Cross-examination
Find the real collisions. With SendMessage, give each debater the strongest opposing point, quoted accurately, and ask for a direct answer:

- "X says this fails when … Is that true, and how often?"
- "Can you put a number on that cost?"
- "You and Y both cite this. Why do you conclude differently?"

**A missing voice.** If the exchange keeps turning on a field nobody present knows, say so and bring that expert in, approved first. Give them the question and criteria, not the exchange, so that their opening is independent too. Add them to the record.

One round is normal, two at most. Stop when positions stop moving, the costs are clear, or debaters repeat themselves. Do not push for agreement. If a point turns on a fact, check the fact.

## 4. Synthesize
Show the client:

- **Agreed:** what every side accepts
- **Disputed:** each disagreement and the assumption or value behind it
- **Options:** for each, what you gain, what you give up, when it is the right choice
- **Recommendation:** yours, with the reason and what would reverse it. If it is truly balanced, say what the choice depends on
- **Dissent:** the best argument against your recommendation, unsoftened

The client decides. Do not count votes: agents that share a model can share a mistake, so agreement is weak evidence.

## 5. Record
Fill every section of the record; in a project, add a line to `log.md`. Once the client decides: `python scripts/team.py decide <debate file> --said "<their words>"`. It refuses an incomplete record. Then save the decision for later work:

`python scripts/memory.py add decision "<decision>" --why "<reason>" --limits "<what would reverse it>" --by <mentor slug>`

If the debate taught you something about how one expert argues or errs, add it with `team.py learn`. When the outcome is known later, `memory.py edit` the decision with `--outcome`, so the next debate starts from what really happened.
