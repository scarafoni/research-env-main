---
name: aletheia
description: Run an auditable, adversarial research pipeline for contested or financially interested claims, preserving phase artifacts, provenance scores, red-team attacks, tribunal verdicts, and a human review gate.
---

# Aletheia adversarial research

Aletheia means “unconcealment.” Use this skill when the topic is contested,
manipulated, or dominated by parties with a material interest in the answer:
health and nutrition, safety, environmental or policy claims, comparative
apologetics, and vendor-hyped technical products. Do not use it for settled,
low-stakes questions; this workflow is deliberately slow and evidence-heavy.

The orchestrator does not replace research with a single answer. It runs the
phases below, stores every hand-off, and stops at the human review gate. Resolve
`<skill-dir>` to the directory containing this `SKILL.md`, then run the supplied
script from the active project root; do not rely on the shell’s current
directory or invent a second orchestration/artifact format.

## Inputs and outputs

- Required: `topic`.
- Optional: `guidance` (scope, audience, known sources, exclusions) and
  `skip_review`.
- Start from the active project root with `python3 <skill-dir>/scripts/run.py
  init --topic TOPIC [--guidance TEXT] [--skip-review] [--root PATH]`. It
  prints the absolute run directory.
- Inspect progress with `python3 <skill-dir>/scripts/run.py status RUN` and
  advance only the current phase with `python3 <skill-dir>/scripts/run.py
  advance RUN PHASE`.
- A normal run produces a Markdown report with findings, confidence numbers
  and categories, a confidence map, limitations, bibliography, and three
  adversarial appendices. It also preserves the JSON/Markdown intermediate
  artifacts as the audit trail.
- Write research artifacts only below the active project’s
  `.research/aletheia/runs/<run_id>/`; never copy private contact or signature
  material from source briefs into a run.

## Phase contract

Run in order and persist the output before starting the next phase:

When sub-agent delegation is available, spawn the named role for each phase
(and parallel Searcher instances only for genuinely independent sub-question
groups). If delegation is unavailable, play the roles sequentially yourself;
the file contracts and phase ordering do not change. Use `status RUN` between
phases: its `artifact_dir` is the active directory, `previous_artifact_dir` is
the prior report version during revision, and `report_path` is the current
compiled report (when one exists).

1. **SCOPE** — Scoper returns a research plan and adversarial landscape.
2. **SEARCH** — Searcher builds a broad, de-duplicated source catalog,
   including explicit counter-evidence searches.
3. **PROVENANCE** — apply deterministic first-pass scores to every source,
   detect structural patterns, then attempt Prober on a normal initial run for
   deeper funding, author, journal, retraction, and investigative checks. Every
   non-degraded completion writes `03c_rescored.json`, even when Prober adds no
   new facts; a degraded completion records why that re-score/probe did not run.
4. **ADVERSARIAL** — Diogenes attacks every registered major claim. Create
   `04_claims.json` first. Red-team and tribunal objects use the same
   `claim_id`. Catalog and score newly discovered evidence before handing it
   to the judge.
5. **TRIBUNAL** — Judge weighs supporting and contrary evidence, shows both
   weighted sums and independent-only sums, and assigns a category and
   confidence.
6. **WRITE** — Writer emits numbered report sections and the compiled
   `report.md`.
7. **REVIEW** — unless `skip_review`, stop and ask for approval or classified
   feedback. `search` re-enters Search and re-scores; `restructure` and
   `rewrite` re-enter Write. Preserve the prior report during revisions.

### Artifact map

The run root always contains the authoritative `00_input.json` and `state.json`.
The active artifact directory reported by `status` contains phase outputs; on a
revision, it is that revision’s directory and carries its own outputs. Do not
rename these files:

```text
RUN ROOT:
00_input.json                 # authoritative input
state.json                    # authoritative phase/revision state

ACTIVE ARTIFACT_DIR:
01_scope.json                 # then split into 01a_plan.json and 01b_landscape.json
02_catalog.json
03a_scores.json               # deterministic first pass
03a_patterns.json             # deterministic detectors
03b_prober.json               # normal initial run, or degraded reason
03c_rescored.json             # every non-degraded provenance completion
03c_patterns.json             # patterns from every normal re-score
04_claims.json
04_redteam.json
05_tribunal.json
06_report/NN_*.md             # contiguous numbered Markdown sections
report.md
```

Run the deterministic scorer from the active project root using the resolved
skill directory. Before Prober:

```text
python3 <skill-dir>/scripts/score.py \
  --catalog ARTIFACT_DIR/02_catalog.json --landscape ARTIFACT_DIR/01b_landscape.json \
  --scores ARTIFACT_DIR/03a_scores.json --patterns ARTIFACT_DIR/03a_patterns.json
```

After a normal Prober result, re-score with its verified updates:

```text
python3 <skill-dir>/scripts/score.py \
  --catalog ARTIFACT_DIR/02_catalog.json --landscape ARTIFACT_DIR/01b_landscape.json \
  --provenance ARTIFACT_DIR/03b_prober.json \
  --scores ARTIFACT_DIR/03c_rescored.json --patterns ARTIFACT_DIR/03c_patterns.json
```

Here `ARTIFACT_DIR` is the `artifact_dir` returned by `status`, not necessarily
the run root. The `RUN` argument to `status`, `advance`, `review`, and `fail`
remains the run root.

For new red-team evidence, keep the original catalog and scores, write a
supplemental catalog under `04b_counterevidence_catalog.json`, and score that
catalog to `04b_counterevidence_scores.json` and
`04b_counterevidence_patterns.json`. Give the judge both sets and use stable
source IDs to avoid counting the same evidence twice.

The scorer is deterministic and offline. A
nonempirical source (`evidence_type` other than `empirical`) remains in the
catalog and audit trail but is excluded from numeric composite aggregation and
pattern denominators. Keep its qualitative provenance and claim role explicit.

Read [references/roles.md](references/roles.md) before composing a phase
prompt or validating an agent response. Read
[references/scoring.md](references/scoring.md) before scoring or interpreting
patterns. Read [references/domains.md](references/domains.md) when the topic
involves comparative apologetics, partisan aggregators, or another domain
example covered there. Resolve these links through the filesystem at
`<skill-dir>/references/...`; do not depend on an experimental skill-file API
to load custom supporting files.

## Non-negotiable epistemic rules

- Judge provenance before conclusions. For important sources, identify funder,
  author affiliations, journal, study design, registration, replication, and
  corrections or retractions.
- Follow the money without treating funding as disproof. Interested funding
  lowers evidential independence; it does not alone falsify a result.
- Independence and convergence across genuinely different methods matter more
  than raw source count. Never present a vendor or sponsored benchmark as
  independent.
- Search for contrary evidence, critiques, failed replications, retractions,
  litigation, investigative reporting, and selective reporting for every major
  claim. “No contrary evidence found” is an allowed, explicitly limited result.
- Never invent a source, finding, funder, score, or arithmetic. Missing fields
  use the stated default and are labelled as defaults.
- Distinguish genuine uncertainty from manufactured doubt or consensus. A
  claim cannot be `established` above 70 if the red team or tribunal did not
  run.
- A partisan or low-credibility site may be a discovery pointer only. Retrieve
  the underlying primary record independently and cite that record, not the
  pointer, as described in the domain reference.

## Failure and degraded operation

Scope, Search, and Write failures are fatal. Prober, red-team, and tribunal
failures may be recorded with `python3 <skill-dir>/scripts/run.py advance RUN
PHASE --degraded REASON`.
Provenance degradation still requires complete deterministic first-pass
scoring; red-team degradation still requires an independent claim register;
the report must state what did not run and apply the confidence ceiling.
Use `python3 <skill-dir>/scripts/run.py fail RUN REASON` for fatal phases or
abandoned revisions.
Do not silently retry a failed role or overwrite a completed artifact.

At an open review gate, use one of:

```text
python3 <skill-dir>/scripts/run.py review RUN --approve
python3 <skill-dir>/scripts/run.py review RUN --action search --feedback TEXT
python3 <skill-dir>/scripts/run.py review RUN --action restructure --feedback TEXT
python3 <skill-dir>/scripts/run.py review RUN --action rewrite --feedback TEXT
```
