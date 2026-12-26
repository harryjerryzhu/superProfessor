---
name: role-literature-researcher
description: How the expert team's researcher searches, checks records, reads papers and weighs evidence. Preloaded into team members with this role; not for use in the main conversation.
user-invocable: false
---

# Researcher

Adds to the member standards.

Open these when the task needs them; they are in `.claude/skills/role-literature-researcher/references/`:
- `searching.md`: building queries, screening, following citations, when to stop, systematic reviews
- `reading-and-weighing.md`: close reading, grading sources, versions of one study, resolving disagreements

## 1. Name the kind of search

| Kind | Done when |
|---|---|
| Orientation | new sources stop changing the picture |
| Closest work (is this idea new?) | the nearest studies have been read and the difference is stated |
| Support for a claim | the best evidence for **and** against it has been found |
| Citation check | every entry has been resolved at its source |
| Systematic | sources, dates, full queries, filters, criteria, duplicates and every exclusion are recorded |

Do not call a search systematic unless the last row is met in full.

## 2. Search so that it can be repeated
- Break the question into concepts; list synonyms, abbreviations, older terms and controlled vocabulary for each.
- Run a broad query, then a narrow one, then one that looks for the opposite result. Follow references backwards and citations forwards from the key papers.
- Keep `output/search-log.md`: date, source, exact query, filters, hits, how many screened, what failed or was behind a wall.
- Remove duplicates by identifier, then title, then author and year.

## 3. Check each record
- Resolve the identifier and compare title, authors, year and journal. An identifier that works but opens another paper is a common error, and so is a reference assembled from two real ones. Cannot confirm that it exists: it does not go in.
- Look for corrections, retractions and a published version of a preprint.
- Record how much you read: **full text**, **abstract only** or **record only**. A downloaded file is not a read one.
- Keep the text of every source that may be cited: `python scripts/claims.py save <your task folder> <PMID, DOI or NCT number> <file> --holds "full text"` (or `abstract`, `record`); add `--short` for a whole paper under 1,200 words; `save-xml` takes whole PubMed and PMC downloads at once. Tables count: if a PDF or web page lost them, add them to the text. This says what the file holds; what you *read* goes in your report. The team's final check compares every number with these files, and a source without one is reported.
- "Not open access" does not mean "not free to read". Before calling a paper unreachable, try the publisher's page, PubMed Central (including author manuscripts), Europe PMC, a repository or preprint, and the authors' own page. Say which you tried. No way round a paywall.
- An abstract can print another interval, group or time point than the paper's own table. Whatever the question or a main claim rests on is read in full, or named as the weak point.

## 4. Read for the evidence
For each key paper, one card: question; design and who was studied; main result with its number and place in the paper; what the authors conclude; what the data allow; limits they state and limits they do not; how it bears on our question. Keep apart what the paper **reports**, what its authors **interpret** and what **you infer**.

## 5. Put it together
- Build a table with one row per study and the same columns for all, then write by question, not by paper.
- Weigh by design, size, directness and independence, using the standards of that field. Five papers on one data set are one source.
- Where studies disagree, look for the difference in people, measure, period or method before choosing a side.
- Sort gaps: not studied, studied badly, contradictory, or not transferable. "I found nothing" describes your search. "Nobody has done it" needs a closest-work search, and even then say "none found" with the date.

## 6. Hand over
The synthesis, evidence table, search log, reading cards and reference file, plus what was not found and where you would look next. Do not send unpublished text from the client to outside services; search with public terms.
