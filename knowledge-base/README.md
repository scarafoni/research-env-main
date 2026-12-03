# Knowledge Base

A conflict-aware knowledge base template using `llmwiki` and `factbase`. Drop in
raw source material, compile concept pages, distill atomic facts, detect
contradictions, settle on canonical answers.

## How it works (two stores, three gates)

```
                 sources/            wiki/                 claims/
            (raw source material) (generated pages)   (atomic, resolved facts)
                    │                  │                     │
   ingest ─────────►│──── llmwiki ────►│──── distill ───────►│──► delivery-doc/
                    │     compile      │     (manual)        │
                    └──── llmwiki ─────┘                     └── factbase check
                          owns these                            verify.py
                                                                owns this
```

- **`sources/`** — raw documents (markdown, exported PDFs, etc.) with llmwiki
  frontmatter. Owned by `llmwiki`.
- **`wiki/`** — concept pages `llmwiki compile` generates from sources. Owned by
  `llmwiki`.
- **`claims/`** — the durable artifact: atomic claims, organized by **framing**
  folder, with a `cluster`/`status` model that drives map-then-settle. Owned by
  `factbase` (contradiction detection) + `verify.py` (epistemic gate).

The three gates never overlap:

| Gate | Tree | Concern |
|---|---|---|
| `llmwiki lint` / review policy | `wiki/`, `.llmwiki/` | page **generation quality** |
| `factbase check` | `claims/` | fact-level **contradiction detection** |
| `verify.py` | `claims/` | frontmatter **epistemic invariants** |

See [.llmwiki/README.md](./.llmwiki/README.md) for why this separation matters
(and why factbase must never scan `sources/`/`wiki/`).

## Layout

```
sources/            raw documents (llmwiki-owned)
wiki/concepts/      generated concept pages (llmwiki-owned)
.llmwiki/           llmwiki config + state (config.json review policy, schema.json)
claims/
  what-it-is/       definitional claims
  what-it-does/     behavioral claims
  what-it-promises/ commitment / SLA claims
  architecture/     structural claims
  deployment/       operational claims
.factbaseignore     scope guard: factbase scans claims/ ONLY
perspective.yaml    factbase perspective config (fill in your domain focus)
verify.py           epistemic gate over claims/
search_claims.py    CLI keyword search over claims/
mcp_server.py       MCP server exposing search_claims + search_wiki tools
delivery-doc/       final output document (consumes claims/)
SCHEMA.md           the claim frontmatter contract
SETUP.md            per-platform install (incl. the factbase glibc gotcha)
```

## Workflow

1. **Ingest** raw material into `sources/*.md` (docs, PDFs, decks).
2. **Compile** `llmwiki compile` → `wiki/concepts/`.
3. **Distill** atomic claims from wiki/sources into `claims/<framing>/`, as
   `candidate`s grouped by `cluster`. Cite raw `sources/` + stamp `sha256`.
4. **Detect** contradictions: `factbase scan` + `check` over `claims/`.
5. **Settle**: pick one `canonical` per cluster; mark losers `superseded`. A
   second canonical makes `verify.py` fail — that is the arbitration trigger.
6. **Verify**: `python3 verify.py` must exit 0.
7. **Draft** the delivery doc, citing canonical claims.

## Quick start

```bash
nvm use 24
pip install pyyaml
python3 verify.py        # gate over claims/ (exits 0 on empty)
# see SETUP.md for llmwiki + factbase install
```

See [SCHEMA.md](./SCHEMA.md) for the claim contract and [SETUP.md](./SETUP.md)
for installing the tools.
