---
name: research
description: Run a focused, evidence-led research pass in the current project and return a traceable answer.
---

# Focused research

Use this skill for one bounded question whose answer can be supported by a small, relevant set of sources. Use deep-research for a question with competing explanations, several linked subquestions, or a result that may change multiple project decisions.

## Orient to this project

1. Confirm the repository root and read the project instructions that exist: AGENTS.md, CLAUDE.md, README.md, RESEARCH.md, and any local research or knowledge-base guidance.
2. If a project-specific research skill under .opencode/skills applies, read it too. Its domain rules and source-of-truth rules take precedence over this portable workflow.
3. Locate the project’s evidence store. It may be knowledge-base/sources and knowledge-base/claims, a research library, a delivery-doc tree, or another documented local convention. Treat generated pages and machine indexes as orientation unless the project explicitly says they are editable.
4. Check existing findings before searching. Reuse sources and claims, and identify disagreements rather than silently duplicating them.

## Use only available tools

Discover what is actually connected in the current session. If research MCP tools are available, use search_papers, list_claims, ingest_pdf, render_pdf, or the project’s equivalent according to local instructions. If they are not available, use the available browser/search tools, local files, or primary documents instead.

Never claim that a tool ran when it was unavailable. Never substitute a search-result snippet for the underlying source. If a missing tool prevents a material check, state that limitation in the result and leave the claim appropriately uncertain.

## Research and synthesis

1. State the question, scope, decision context, and the evidence that would answer it.
2. Prefer primary sources, official records, original datasets, and specialist scholarship. Use secondary sources to locate evidence and to represent serious disagreement.
3. Read the sources used in the answer. Record stable URLs or local paths, access dates when relevant, and the exact fact each source supports.
4. Separate source statements, calculations, assumptions, and your own inference. Do not turn an estimate or one source into a settled fact.
5. Reconcile the result with existing project claims. Note contradictions, missing perspectives, and important evidence gaps.
6. Stop when the bounded question is answerable or another search is unlikely to change the conclusion.

## Preserve work safely

Only write durable notes, source records, claims, or delivery documents when the request and the repository instructions authorize them. Follow the local schema exactly, including frontmatter, IDs, source hashes, confidence tiers, and validation commands. Keep claims atomic and preserve the project’s candidate-versus-settled protocol.

Do not modify generated wiki pages, Aletheia artifacts, machine-readable state/index files, or unrelated project files unless the project’s own instructions explicitly make that part of the requested workflow. Do not create a new database or invent a source record when the required evidence is unavailable.

Before reporting completion, run the project’s documented verifier or tests when they are relevant and available. Report the answer first, then the evidence, uncertainty, files changed, and any verification result.
