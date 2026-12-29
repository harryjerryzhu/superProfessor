# superProfessor

**An expert team that runs inside Claude Code.** You describe a job. A front desk clarifies it, a mentor plans and supervises it, specialists do the work, and an independent reviewer checks it before you are asked to approve it.

It is made for work where a mistake is costly: research reviews, evidence reports, data analysis, proposals, and decisions with real trade-offs. For a quick question, plain Claude is faster and cheaper.

**Contents:** [How it works](#how-it-works) · [Install](#install) · [First job](#your-first-job) · [Applications](#what-to-use-it-for) · [Manual](#manual) · [Structure](#structure) · [Limits](#limits) · [Troubleshooting](#troubleshooting) · [Credits](#credits) · [License](#license)

## How it works

```
You <-> Ru Hua (front desk) -> Uncle Tat (mentor) <-> team members
You <----------------------->  Uncle Tat          <-> Bao Longxing (reviewer)
```

| Role | Who | What they do |
|---|---|---|
| Front desk | Ru Hua (如花) | Clarifies your request, answers simple ones, keeps the team's memory |
| Mentor | Uncle Tat (达叔) | Agrees the plan with you, runs the team, writes the final report |
| Reviewer | Bao Longxing (包龙星) | Checks work he had no part in |
| Writer | Eldest Brother (大师兄) | Reports, articles, proposals |
| Researcher | Second Brother (二师兄) | Maps a field from primary sources |
| Data analyst | Third Brother (三师兄) | Cleans, explores and tests data |
| Slide preparer | Sixth Brother (六师弟) | Turns agreed content into slides |
| Engineer | Sing (阿星) | Software, scripts, automation |

When a job needs an expert the team does not have, the mentor researches the field and drafts one for you to approve.

Errors made early spread quietly, so checking starts early:

1. **Your requests are numbered.** Each one has to reach a task and be answered in the final report.
2. **Each stage is checked before the next is built on it.**
3. **A script compares the final text with its sources.** It looks for numbers no cited source has, "no study has..." without a search, "doubled" without a sum, broken citations and leftover drafts. Review does not open until each is fixed or explained.
4. **The final review has three parts:** sources, numbers, and the argument as a whole. The overall verdict cannot be better than any part's.

You decide three things: the plan, any person used for the first time, and the finished work.

## Install

You need:

- [Claude Code](https://code.claude.com/docs/en/overview), in the terminal, the desktop app or an IDE
- [Python](https://www.python.org/downloads/) 3.10 or later, which must run as `python`. No other packages

**1. Get the files.** On this repository's GitHub page, choose **Code > Download ZIP** and unzip it, or copy the address shown there and run:

```
git clone <repository address> superProfessor
```

**2. Switch on the guard.** In the `superProfessor` folder, run this once:

```
python scripts/guard.py --install
```

It creates `.claude/settings.json`, which makes Claude Code run `scripts/guard.py` before file edits and shell commands. It is not switched on for you because it runs code on your computer; read the script first if you like. The team works without it, but skipped steps and invented approvals are then not blocked.

**3. Check the installation.**

```
python -m unittest discover -s scripts
```

It should end in `OK`.

**4. Start.** Open Claude Code **in this folder** and type `/front-desk`.

## Your first job

1. Type `/front-desk` and say what you want, in any language. For example: *"I need a two-page report on whether we should move our shop to online ordering. The owner will decide with it next week."*
2. Ru Hua asks what is missing, usually with a recommended answer, and shows you your requests as a numbered list. Correct it: the team is held to this list.
3. Uncle Tat shows you a plan, the people and the reviewer. Everyone starts as **not yet approved**, so you approve each person the first time.
4. The team works. You are asked only for decisions that are yours.
5. You receive the reviewer's bottom line word for word, the final report and the files. Approve them or ask for changes.

**Type your approvals in the conversation, in your own words.** "Approve the plan" is enough. The guard compares the recorded quote with what you typed, and refuses it if they do not match.

## What to use it for

| You want | You could say |
|---|---|
| A research review or evidence report | "Review what is known about X since 2020, for clinicians, with checked references" |
| Data analysis | "Does this sales file show that the promotion worked?" |
| A decision | "Debate this: should we build or buy?" |
| A review of your own document | "Review my manuscript before I submit it" |
| A presentation | "Turn this approved report into ten slides for the board" |
| Software or automation | "Build a script that merges these monthly files, with tests" |
| A specialist | "Create an expert in medical statistics" |

## Manual

### Things you can say

| Say | What happens |
|---|---|
| `/front-desk <request>` | Starts a job or answers a simple question |
| `/mentor <question>` | Goes straight to the mentor, with no project |
| "Where does my project stand?" | Shows progress and picks the project up again |
| "Remember that I prefer short reports." | Saves it for every later job |
| "What do you know about me?" / "Forget that." | Shows or removes what is remembered |
| "Run a self-check." / "Check for updates." | Looks after the system |

### Experts
Each expert is one file with a role, a field, triggers and lessons. New ones start from a template in [`role_template/`](role_template/README.md), which shows the role's principles and workflows, and need your approval. If there is no template for a role, the team makes one first and keeps it there. After a job, what worked and what to avoid is added to that person's file. To change one person, edit their file; to change everyone in a role, edit its `role-` skill; to change how everyone works, edit the shared standards.

### Memory
Search ranks by how well the words match, how recent a memory is, and what it is linked to. Memories used together on different days become linked by themselves, and unused links fade. Memory stays in this folder; whatever is recalled becomes part of your conversation with Claude.

### Debates
Two to four experts argue independently, then answer each other's strongest point. The record keeps every position, the best argument against the recommendation, and your decision.

### Reviews
The reviewer starts cold: without the mentor's opinion or the team's memory. If you disagree with a verdict, you can go ahead anyway, and the record says so. When a subject takes training to judge, the front desk adds a reviewer who knows the field.

A project with one dependent stage takes at least four reviewer runs. For one short deliverable, ask for a single review.

### Commands
The team runs these for you. They are useful for looking things up yourself; add `--help` to any script.

| Command | Shows or does |
|---|---|
| `python scripts/team.py status` | Projects and their progress |
| `python scripts/team.py roster` | Everyone, and any errors in their files |
| `python scripts/team.py templates` | The role templates there are |
| `python scripts/team.py audit` | Every approval and step, and whether the record is intact |
| `python scripts/claims.py check <project>` | Numbers, absence claims, ratios and citations in the final text that its sources do not bear out; traces of AI tools and stock AI phrases |
| `python scripts/claims.py sheet <project>` | Each cited sentence beside its sources' own words, and sources saved but never cited |
| `python scripts/summon.py "<task>"` | Who fits a task |
| `python scripts/memory.py recall "<words>"` | Searches the team's memory |
| `python scripts/update.py --package <file>.zip` | Packs a clean copy to share |

## Structure

```
superProfessor/
├── CLAUDE.md                   rules that hold everywhere
├── README.md                   this file
├── LICENSE                     MIT
├── core-files.json             version and fingerprints of the system's own files
├── .claude/
│   ├── agents/                 members and reviewers, one file each
│   ├── settings.json           switches on the guard (made by guard.py --install)
│   └── skills/
│       ├── front-desk/         Ru Hua, and guides for memory and system care
│       ├── mentor/             Uncle Tat: workflow, analysis, research projects, ideas and design, debates
│       ├── member-standards/   how every member works
│       ├── reviewer-standards/ how every reviewer checks
│       └── role-*/             one skill per role, loaded with the people in it: data-scientist,
│                               manuscript-writer, literature-researcher, slide-preparer,
│                               engineer, manuscript-reviewer
├── mentors/                    mentors' fields, one file each
├── role_template/              templates for new mentors, members and reviewers
├── scripts/
│   ├── team.py                 projects, approvals, stages, debates, audit trail
│   ├── claims.py               compares the final text with the sources it cites
│   ├── traces.py               finds what AI tools and habits leave in a text; used by claims.py
│   ├── memory.py               the team's memory
│   ├── summon.py               finds the right person
│   ├── guard.py                refuses edits that skip a step
│   ├── update.py               updates and packages the system
│   └── test_*.py               tests
├── memory/                     your memory and audit trail (not in Git)
├── projects/                   your projects (not in Git)
└── TEAM_INDEX.md               list of everyone (generated)
```

Each project gets its own folder:

```
projects/<date-title>/
├── brief.md      what you asked for, numbered
├── plan.md       what was agreed
├── log.md        requests, decisions and approvals
├── inputs/       your files
├── tasks/        one folder per task
├── checks/       stage checks by the reviewer, and the claims beside their sources
├── debates/      records of debates, if any
└── final/        the report, the deliverables and the review
```

### Your data and Git
`.gitignore` keeps `memory/` and `projects/` out of Git. Experts you add and lessons written in profiles **are** included, so read them before you publish a copy. `update.py --package` leaves out all of these.

## Limits

- **AI checks AI.** Every role runs on an AI model that can share the same blind spots. For high stakes, also ask a human expert.
- **The guard is a guard rail, not a lock.** It checks file edits exactly, but shell commands only for the obvious cases. If it fails, work goes on without it.
- **The audit trail shows careless tampering.** Someone who rewrites the whole file and its seals can still hide it.
- **No traces of AI is not the same as hiding AI.** The check removes tool residue and stock phrases. It knows common ones only, promises nothing about AI detectors, and leaves true statements about the use of AI in place. The authors remain responsible for disclosing it.
- **The script checks numbers, not meaning.** A real number used for the wrong people or the wrong period passes it, and it misses many wrong small numbers. It reads Markdown, Word and PowerPoint, not PDF. The reviewers get each claim beside its sources' own words for the rest.
- **It is slow and uses many tokens.** In one test, on a 12,800-word manuscript with 16 planted errors, a single reviewer found 15 and a three-part review 16, at about three times the tokens. That is too close to call from one run.
- **It needs Claude Code.** The ordinary Claude chat does not load this folder's agents and instructions.

## Troubleshooting

| Problem | Try |
|---|---|
| `/front-desk` is not recognized | Open Claude Code in the `superProfessor` folder itself, then start a new session |
| `python` is not found | Install Python 3.10 or later. If only `python3` exists, make `python` point to it; the guard needs it too |
| An approval is refused | Type the approval in the same conversation. Choices clicked in a pop-up may not be recognized |
| The guard blocks something it should not | Its message says what to do instead. To switch it off, set the environment variable `TEAM_GUARD=off` before starting Claude Code |
| An update from 1.6.3 or earlier says that a file `is not a core file` | The old updater does not know the new folders. Run the new copy's updater on your folder once: `$env:TEAM_ROOT="<your folder>"; python <new copy>/scripts/update.py --from <new copy>`, then again with `--apply` |
| Nobody matches a task | Name the person, or ask for a new expert |

## Optional skills

- `nature-figure`, from [nature-skills](https://github.com/Yuan1z0825/nature-skills) (Apache-2.0). Figures for manuscripts. Put it in `.claude/skills/nature-figure/` and the data analyst uses it; without it, they use what is installed.
- `academic-humanizer`, from [AIScientists-Dev/academic-humanizer](https://github.com/AIScientists-Dev/academic-humanizer) (MIT). Removes AI-sounding phrasing from manuscripts and proposals. Put it in `.claude/skills/academic-humanizer/` and the writer uses it; without it, they use the shorter list in their role skill. Its examples add numbers and cut citations, so tell the writer to do neither. It does not replace disclosing the use of AI.
- `grilling` / `grill-me`, from [mattpocock/skills](https://github.com/mattpocock/skills) (MIT). The interview method in the front desk and mentor skills is adapted from it, so the team works without it.
- [HKUSTDial/Supervisor-Skills](https://github.com/HKUSTDial/Supervisor-Skills) (CC BY-NC-SA 4.0, non-commercial). Aimed at writing and reviewing research papers, mainly in computer science.

## Credits

The structure (router, summonable expert files, research before creating an expert, debates, shared memory with links that grow through use, checks before each tool call, self-update) is inspired by [Professor Synapse](https://github.com/profsynapse/professor-synapse). No text or code was copied from it.

The role skills, the guides to research projects and design and the role templates combine ideas from five skill collections, rewritten for this team. No text or code was copied from them, and none of them is needed to use the team.

| Collection | Ideas used | License |
|---|---|---|
| [norman-skill](https://github.com/N-tongxue/norman-skill) | Testing ideas against the closest work, removing needless defensive wording, manuscript audits | none stated |
| [nature-skills](https://github.com/Yuan1z0825/nature-skills) | Independent unit, figure planning, checking references, blind reviews, consistency checks | Apache-2.0 |
| [Light-Science](https://github.com/Light0305/Light-Science) | Moving between research stages, run records, separating valid from successful, status of a finding | MIT |
| [academic-research-skills](https://github.com/Imbad0202/academic-research-skills) | Devil's advocate questions, how reviewers go wrong, grading sources | CC BY-NC 4.0 |
| [SCI-Skills](https://github.com/DT-wanf/SCI-Skills) | Claim and evidence planning, search records, answers to reviewers, story of a talk | Apache-2.0 |

The characters' names are a nod to Stephen Chow's comedies.

## License

[MIT](LICENSE). You may use, change and share it, as long as the copyright and license notice stays with it. The optional skills above have their own licenses.
