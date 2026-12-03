# Setup

This library uses two off-the-shelf tools plus one thin verifier:

- **`llmwiki`** (`llm-wiki-compiler`) — raw sources → wiki concept pages.
- **`factbase`** — fact-level contradiction detection over `claims/`.
- **`verify.py`** — epistemic gate over `claims/` (stdlib + PyYAML).

## Prerequisites

| Tool | Requirement |
|---|---|
| Node.js | **24+** (hard minimum for `llmwiki`). Use `nvm install 24 && nvm use 24`. |
| Python | 3.10+ with `PyYAML` (for `verify.py`). |
| factbase runtime | glibc **≥ 2.38** OR Docker (see the factbase section — this is the one real gotcha). |

The repo pins Node via [.nvmrc](./.nvmrc) (`24`).

## 1. llmwiki

```bash
nvm use 24
npm install -g llm-wiki-compiler
llmwiki --version          # expect >= 0.11.0
```

**Provider (LLM, costs money).** Default is Anthropic:

```bash
export ANTHROPIC_API_KEY=sk-ant-...
```

Local / no-paid-API alternatives:

```bash
export LLMWIKI_PROVIDER=ollama  OLLAMA_HOST=http://localhost:11434/v1
# or
export LLMWIKI_PROVIDER=openai  OPENAI_BASE_URL=http://localhost:.../v1  OPENAI_API_KEY=dummy
# or GitHub Copilot fallback:
export LLMWIKI_PROVIDER=copilot GITHUB_TOKEN=$(gh auth token)
```

## 2. factbase — read this before you assume `npx` works

factbase is distributed via npm, but **the npm package ships a prebuilt binary
that requires glibc 2.38/2.39**. On older Linux (e.g. Ubuntu 22.04 = glibc 2.35)
both `npx @everyonce/factbase` **and** a `cargo` source build **fail** — the
source build links a bundled onnxruntime compiled against the newer glibc ABI
(`undefined symbol: __isoc23_strtoll`).

Pick the path for your platform:

### macOS / Linux with glibc ≥ 2.38 — just use npx

```bash
npx @everyonce/factbase --help
npm i -g @everyonce/factbase      # optional global install
```

### Linux with glibc < 2.38 — Docker (recommended)

Run factbase inside a newer-glibc container, mounting the repo and scoping it to
`claims/`:

```bash
docker run --rm -v "$PWD":/work -w /work/claims ubuntu:24.04 bash -c \
  'apt-get update -qq && apt-get install -y -qq nodejs npm >/dev/null && \
   npx -y @everyonce/factbase scan'
```

(For repeated use, bake a small image with Node 24 + factbase preinstalled.)

### Linux with glibc < 2.38 — cargo without onnx (alternative)

Build from source with the ONNX local-embedding feature disabled, and use an
Ollama embedding backend instead:

```bash
ollama serve &                                  # must be running
cargo install --git https://github.com/everyonce/factbase.git \
  --no-default-features --features mcp
# configure ~/.config/factbase/config.yaml to use the ollama embedding backend
```

### factbase scope — hard rule

factbase injects `<!-- factbase:HEXID -->` headers into the files it scans.
**Always** run it scoped to `claims/` (working dir `claims/`), **never** at the
repo root. A root scan would mutate `sources/`/`wiki/` and trigger an llmwiki
recompile write-war. [.factbaseignore](./.factbaseignore) is the backstop.

## 3. verify.py

```bash
python3 verify.py        # exit 0 = clean, 1 = errors, 2 = no claims/ dir
```

No install beyond PyYAML (`pip install pyyaml`).

## 4. mcp_server.py (optional)

Exposes `search_claims` and `search_wiki` as MCP tools for agent access.

```bash
pip install mcp pyyaml
python3 mcp_server.py    # stdio transport
```

Register in your agent config as a stdio MCP server pointing to `mcp_server.py`.
