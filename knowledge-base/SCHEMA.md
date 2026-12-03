# Claim schema — the `claims/` frontmatter contract

Every file under `claims/<framing>/*.md` is an **atomic claim** about your
subject domain. This document is the authoritative contract for claim
frontmatter. `verify.py` enforces it mechanically; this file explains it for
humans.

## Why claims exist (the two-store design)

This repo has two ownership trees:

| Tree | Owner | Grain | Purpose |
|---|---|---|---|
| `sources/`, `wiki/` | `llmwiki` | narrative | raw source material + generated concept pages |
| `claims/` | `factbase` + `verify.py` | atomic facts | the **durable, resolved knowledge artifact** |

`claims/` is the deliverable. `sources/` and `wiki/` are upstream feeders.
Contradiction detection (factbase) and settlement (the `status`/`cluster` model
below) happen **only** in `claims/`. See [.llmwiki/README.md](./.llmwiki/README.md)
for why the three gates do not overlap.

## Framing = the folder, not a field

A claim's **framing** is its parent folder. The five framings:

```
claims/what-it-is/        — definitional ("X IS a Y")
claims/what-it-does/      — behavioral ("X DOES Y")
claims/what-it-promises/  — commitment ("X PROMISES Z / SLA")
claims/architecture/      — structural ("X is BUILT as ...")
claims/deployment/        — operational ("X is DEPLOYED via ...")
```

factbase derives a fact's type from its parent folder, so framing is **positional**.
Do **not** duplicate it as a frontmatter field. If you do add a `framing:` key,
`verify.py` requires it to equal the folder name (so the two can't drift).

A claim that seems to span framings is really **two claims** in two folders,
linked by a shared `cluster` id (below).

## The two-phase protocol: `cluster` + `status`

The whole point of this library is: **map all competing framings of a question
first, then settle on one canonical answer.** A boolean `settled:` flag cannot
express "all competitors resolved", so we use a cluster id + a status enum.

- **`cluster`** — the *question* multiple claims compete to answer
  (e.g. `uptime-promise`, `system-definition`). A cluster can span framing
  folders.
- **`status`** — one of:

  | status | meaning | phase |
  |---|---|---|
  | `candidate` | a mapped framing of the question, not yet settled | Phase 1 (map) |
  | `canonical` | the settled winner — exactly one per cluster | Phase 2 (settle) |
  | `superseded` | a settled loser, retained for history | Phase 2 (settle) |
  | `rejected` | discarded (wrong/outdated), retained for audit | either |

`verify.py` enforces **at most one `canonical` per cluster**. Two canonicals in
one cluster ⇒ verify **FAILS** ⇒ that is the signal that contributors must
arbitrate. The gate is the arbitration trigger.

## Frontmatter fields

```yaml
---
id: claim-0001                 # REQUIRED, unique across claims/
cluster: system-definition     # REQUIRED, the question this claim answers
status: candidate              # candidate|canonical|superseded|rejected (default candidate)
confidence: STRONG             # REQUIRED, domain establishedness (tiers below)
sources:                       # REQUIRED, >=1, each must resolve to a real file
  - src: sources/my-source.md  # cite RAW sources/, not generated wiki/
    sha256: ab3eb2f1...        # source body hash at distillation time
settled_by: alice              # REQUIRED iff status in {canonical, superseded}
settled_at: 2026-01-01         # REQUIRED iff status in {canonical, superseded}
# framing:  -> DO NOT set; it is the parent folder
---
The atomic claim text goes here, in prose.
```

### Confidence tiers (domain establishedness)

| Tier | Meaning |
|---|---|
| `ESTABLISHED` | stated plainly in primary source, uncontested |
| `STRONG` | well-supported by primary source |
| `MODERATE` | supported but with caveats or single-point sourcing |
| `PRELIMINARY` | inferred, draft, or awaiting confirmation |

> **This is NOT llmwiki's generation-confidence.** llmwiki's confidence measures
> *how well-grounded the compiler's output is* (a quality axis). This tier
> measures *how established the claim is in reality* (a domain axis). Never map
> one onto the other.

### Provenance: cite raw sources, hash for rot detection

- Cite `sources/*.md` as **primary** provenance. `wiki/` pages are
  non-deterministic LLM output and may dangle on recompile — cite them only as
  secondary pointers, never as the sole source.
- The `sha256` is the hash of the cited source's **body** (post-frontmatter) at
  distillation time. `verify.py` recomputes it and prints a `WARN ... sha256
  drift` to stderr (non-blocking) when the source has changed since — your cue to
  re-distill the claim. Use `PENDING-EXTRACTION` to suppress the check for a
  source whose text isn't extracted yet (e.g. a PDF stub).

## Invariants `verify.py` enforces

1. File sits in a valid framing folder.
2. `confidence` is a valid tier.
3. `sources` has ≥1 entry, each resolving to a real file.
4. `status ∈ {canonical, superseded}` ⇒ `settled_by` + `settled_at` present.
5. `id` is unique across `claims/`.
6. ≤1 `canonical` per `cluster`.
7. `status` is a valid value.
8. A `framing:` field (if present) equals the parent folder.

Run: `python3 verify.py` (exit 0 clean / 1 errors / 2 no claims dir).
