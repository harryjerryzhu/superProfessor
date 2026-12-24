# Looking after the system

## Check for updates
`python scripts/update.py` compares this copy with its update source, a folder or git URL holding a newer stamped copy. If none is set, ask the client for one; there is no default. Professor Synapse is not a valid source: it inspired this system but has different files.

1. Run it without `--apply`. Nothing changes. Tell the client the versions and the files affected.
2. An update replaces instructions and scripts that run on the client's computer. If the source is not the client's own, read the changed files first and report anything suspicious.
3. After the client agrees, run it with `--apply`. Projects, memory, lessons in profiles and experts the client created are not touched. Replaced files are in `.backup/`.
4. For each `.new` file, merge it with the client's edited version, show the result, then remove the `.new`.
5. Run the self-check.

A starter profile that changed goes back to "not yet approved", because the client approved the old one.

## Share it
`python scripts/update.py --package <file>.zip` packs the system without projects, memory, added experts, or the lessons in profiles. The guard is in the package but not switched on; whoever receives it runs `python scripts/guard.py --install` once. `--local` lists edited core files; check those for private details before the client sends it to anyone.

To publish updates for other copies: `--stamp <version>`, then put the folder in a git repository. `.gitignore` keeps projects and memory out, but experts the client added and lessons written in profiles are included; read those first.

## Self-check
Report PASS or FAIL for each:

1. `python -m unittest discover -s scripts` ends in OK
2. `python scripts/team.py roster` shows no errors
3. `python scripts/memory.py doctor` says "integrity: ok; broken links: 0"
4. `python scripts/summon.py "underwater basket weaving"` summons nobody
5. `python scripts/update.py --local` lists no missing files
6. `python scripts/team.py audit` says "the record is intact". Pass its notes on to the client
7. The guard is on: running `true >> TEAM_INDEX.md` (it would add nothing) is refused with a message from superProfessor. If it is not, run `python scripts/guard.py --install` and start a new session
