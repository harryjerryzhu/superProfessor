# Role templates

Every new person in the team starts from one of these files. The front desk and the mentor look here first:

```
python scripts/team.py templates
```

If there is a template for the role, `team.py draft` copies it to the right folder, removes the instructions at the top and fills in the name:

```
python scripts/team.py draft member <slug> --name "<Name>" --template data-scientist
```

If there is none, they make one here first, and it is kept for next time:

```
python scripts/team.py new-template member survey-designer --role "survey designer"
```

| Kind | Template | For |
|---|---|---|
| mentor | `mentor` | The supervisor of a field: leads the project and writes the final report |
| member | `member` | The base for new member templates; people are not made from it |
| member | `data-scientist` | Analysis plans, statistics, models, figures |
| member | `manuscript-writer` | Papers, reports, proposals, answers to reviewers |
| member | `literature-researcher` | Searching, checking and appraising sources |
| member | `slide-preparer` | Talks, journal clubs, defences |
| member | `engineer` | Software, simulations, benchmarks |
| reviewer | `reviewer` | An expert who judges any kind of deliverable |
| reviewer | `manuscript-reviewer` | An expert who judges papers, theses and proposals |

The team already has a general person for each member role. Make a new one only when a job needs somebody who knows the field.

## Filling one in
1. Research the field first, and keep the links.
2. Replace every `[bracket]`; `approve` refuses a file that still has one.
3. Show the client. It is approved in their own words, never by editing the file.

## Changing a template
Each template shows its principles, general workflow and core workflows, so you can read how the person thinks and works. There are three sets:

| Set | Templates | Full rules |
|---|---|---|
| Mentor: five modules | `mentor` | `.claude/skills/mentor/` |
| Reviewer: review workflows | `reviewer`, `manuscript-reviewer` | `.claude/skills/reviewer-standards/` |
| Team member: nine principles, five steps | all the others, worded for each role | `.claude/skills/member-standards/` |

The craft of one role is in `.claude/skills/role-<template>/`. It loads by itself with everyone who lists it under `skills:`. A new role can have one too.

The skill decides when the two differ. To change a rule, change the skill first, then the summary in the templates. Profiles that already exist keep their own text.

In a new template, replace every `{{craft: ...}}` with what holds for that role in any field, and leave the `[brackets]` for each profile. `draft` refuses an unfinished template. Keep clients, projects and private details out: templates may be shared.

Forms for briefs, plans, tasks, checks and reviews are not here. `scripts/team.py` writes them, because it also checks them.
