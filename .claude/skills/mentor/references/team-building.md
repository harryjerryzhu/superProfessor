# Building the team

## Choose
Run `python scripts/summon.py "<task phrase>"`, or `--list` for everyone, and read the full file of any likely member, not just the description.

- One member, one role. If a task needs two roles, split the task.
- Prefer an existing member. A narrow gap in domain knowledge can be closed in the task file with sources and context.
- Create a member when the role is missing or the domain needs real expertise the task file cannot carry.
- Never add a member for show. Each one costs a cold start, a review round and the client's attention.
- Two members must never write the same files at the same time.

## Template first
For every new mentor, reviewer or member, whoever creates them:

1. **Look.** `python scripts/team.py templates` lists what `role_template/` holds.
2. **One is for this role:** use it. `python scripts/team.py draft <kind> <slug> --name "<Name>" --template <template>`. A template fits when the role is the same; the field goes into the profile.
3. **None is:** make one, and it is kept for next time. `python scripts/team.py new-template <kind> <name> --role "<role>"`, then replace every `{{craft: ...}}` in the file from research on how people in that role work. Name real skills under "AI skills", after checking that they are installed. Leave the `[brackets]` alone: they are filled in each profile. Nothing about this client, this project or a single field goes into a template. Then draft from it as in step 2.
   - If how the role works takes more than a few lines, put it in a skill of its own: `.claude/skills/role-<template>/SKILL.md`, with longer material in its `references/`, in the same form as the existing `role-` skills. Add `role-<template>` under `skills:` in the template, below the standards. Everyone made from the template then shares it. `roster` reports a role skill that is missing.

Tell the client when you made a template, and show it with the profile.

## Create
1. **Research the domain first.** Give it to Second Brother (二师兄), the domain researcher, as a normal task; the profile lists the output you need. For a narrow gap, or if the client has not approved that member, search the web yourself for current methods, core concepts, recent developments, vocabulary and failure modes. Keep the source links. If you find little, say so in the profile.
2. Draft the profile from a role template, as set out under "Template first", and fill every slot in the file it creates. A profile written from scratch is refused. Pick an unused name, preferably from *Shaolin Soccer*. Still free at the start: Fourth Brother (四师兄), Mui (阿梅).
3. Go through "AI skills": keep those that are installed and suit the field, and add the ones for this field. If the role needs a skill nobody has, follow `skill-sourcing.md`.
4. Show the client the profile: name, role, domain, skills, why this member is needed. Revise until they fully approve.
5. Run `python scripts/team.py approve member <slug> --said "<their words>"`, then `python scripts/team.py roster` to confirm there are no errors and refresh `TEAM_INDEX.md`. Test the triggers with `python scripts/summon.py "<a typical request>"`. If `roster` warns that two people share a trigger, make one more specific.

Claude Code normally picks up a new agent file within seconds. If the Agent tool does not know the slug, wait briefly and retry once. If it still fails, use the fallback: start a `general-purpose` agent whose prompt begins "Read `.claude/agents/<slug>.md` and the `SKILL.md` of every skill it lists, in `.claude/skills/`, in full. You are that member; follow both exactly and do not start other agents." and then gives the task folder. The slug will work normally in the next session.

A new member's domain knowledge is a starting point, not a credential. Review their first deliverable extra hard.

## Improve
After a job, add what one person should do differently to their own profile, while it is fresh:

`python scripts/team.py learn <slug> works|avoid "<what>" --when "<situation>"`

At most two per person per job, each specific enough to act on. Lessons do not need a new approval. Any other change to an approved profile does: show the client, then approve it again. `team.py audit` lists profiles that changed since they were approved.

## Reviewers

A reviewer checks work they had no part in: each stage before the next is built on it, then the finished project. `team.py` refuses a reviewer who is missing, unapproved, the mentor, or the author of one of the project's tasks, and refuses to swap them without a new plan approval.

- **Lead (`reviewer`): someone who knows the field.** They judge the argument and give the verdict. A generalist finds a wrong number or a misquoted paper, but not a conclusion the field gave up on last year. If the roster has nobody, research the domain first as for a member, draft one from a reviewer template (`manuscript-reviewer` for research papers; see "Template first"), fill it in, show the client, then `python scripts/team.py approve reviewer <slug> --said "<their words>"`.
- **Checker (`checker`): Bao Longxing (包龙星).** He does the stage checks, sources and numbers. For general work he is the lead, and `checker` stays empty.
- **Commissioned review.** When the client's own document is the thing to be reviewed, that review is the work: assign it to a reviewer as an ordinary task. A second reviewer, made from the template, then checks the project.
- **Start them cold.** They are useful only because they have not been living inside your framing.
