# Xcode Diff Agent

A FastAPI service that answers questions about differences between Xcode versions, grounded in Apple's own documentation. It is aimed at questions like:

- Which iOS/macOS SDK features were added or removed between two versions?
- What Swift language changes and deprecations does a version bring?
- Which macOS versions can host a given Xcode?
- Which devices and deployment targets are supported?
- What toolchain and dependency differences exist?
- What behaviour changes should I expect when upgrading?

An LLM agent answers each question by calling tools over two data sources, then cites its sources:

1. **Document chunks**: Xcode release notes (`.md` downloads), Apple Developer news, OS release notes, and Swift Evolution / changelogs, chunked and searchable.
2. **Structured facts**: per-version data such as minimum macOS, Swift version, SDKs and deployment targets, ideally extracted from the [Xcode system requirements page](https://developer.apple.com/xcode/system-requirements/). Numeric and tabular answers come from here rather than from the model reading prose.

> **Status:** starter scaffold. It is not wired to real credentials or a production datastore, and the seed data and model IDs are placeholders. Verify them before relying on any output.

## Architecture

```
HTTP POST /ask
      │
      ▼
  FastAPI route ──► Agent loop ──► LLMClient (provider-neutral)
                       │                 ├─ AnthropicDirectClient   (Claude API)
                       │                 ├─ AnthropicVertexClient   (Claude on GCP Vertex AI)
                       │                 └─ GeminiVertexClient      (Gemini on GCP Vertex AI)
                       ▼
                  ToolRegistry
                   ├─ search_docs                ──► DocStore (chunks)
                   ├─ diff_availability          ──► FactsRepo + DocStore
                   └─ get_toolchain_requirements ──► FactsRepo
```

### Model abstraction

All model calls go through `LLMClient` (`app/llm/base.py`). The agent only uses provider-neutral types (`Message`, `ToolSpec`, `ToolCall`, `ToolResult`, `LLMResponse`). Each backend converts to and from its SDK's wire format. SDKs are imported lazily inside each client, so you only need the one you use installed.

| `LLM_PROVIDER` | Class | Notes |
|---|---|---|
| `anthropic` | `AnthropicDirectClient` | Uses `ANTHROPIC_API_KEY` |
| `anthropic_vertex` | `AnthropicVertexClient` | Claude via Vertex AI, using Application Default Credentials |
| `gemini_vertex` | `GeminiVertexClient` | Untested sketch that proves the abstraction fits a non-Anthropic message shape |

To add a provider, implement `LLMClient.complete()` and register it in `app/llm/factory.py`. Nothing else should import a model SDK.

### Agent tools

| Tool | Purpose | Backed by |
|---|---|---|
| `search_docs(query, version?, source_type?)` | Search release notes, news, OS notes and Swift Evolution | `DocStore` |
| `diff_availability(from_version, to_version)` | Structured diff (SDKs, min macOS, Swift, deployment targets) plus release-note passages on features, deprecations and behaviour changes | `FactsRepo` + `DocStore` |
| `get_toolchain_requirements(version)` | Host macOS, bundled Swift, SDKs and minimum deployment targets for one version | `FactsRepo` |

`get_adoption_share(version)` (OS version uptake) is deliberately **not implemented yet**; see the roadmap.

The system prompt (`app/agent/prompts.py`) tells the model to ground every claim in tool output, prefer structured tools for numbers, cite URLs, and state its assumptions when a version is ambiguous.

## Project layout

```
xcode-diff-agent/
├── pyproject.toml              # dependencies; optional extras per provider; dev group
├── uv.lock                     # locked dependency versions (managed by uv)
├── .python-version             # Python version uv uses for local development
├── .env.example                # copy to .env
├── README.md
├── evals/
│   ├── cases/                  # eval cases (one YAML file per case)
│   ├── case.py                 # loads cases
│   └── checks.py               # code checks, pin and evidence checks, run metadata
├── plans/
│   ├── roadmap.md              # phased plan and TODOs
│   └── evals.md                # plan for the evaluation set
├── app/
│   ├── main.py                 # FastAPI app; wires store, facts, LLM and agent in lifespan
│   ├── config.py               # pydantic-settings; all env config lives here
│   ├── versions.py             # version name normalisation
│   ├── api/
│   │   ├── routes.py           # GET /health, POST /ask
│   │   └── schemas.py          # request/response models
│   ├── llm/
│   │   ├── base.py             # LLMClient interface + neutral message/tool types
│   │   ├── anthropic_client.py # direct Claude + Claude-on-Vertex (shared Messages logic)
│   │   ├── gemini_vertex_client.py
│   │   └── factory.py          # picks a client from settings
│   ├── agent/
│   │   ├── loop.py             # tool-use loop, step limit, citation collection
│   │   ├── prompts.py          # system prompt
│   │   └── tools.py            # tool specs, handlers, registry
│   ├── retrieval/
│   │   └── store.py            # Chunk, DocStore protocol, in-memory keyword store
│   ├── facts/
│   │   └── repo.py             # structured per-version facts + diffing
│   └── ingestion/
│       ├── sources.py          # list of documents to ingest
│       ├── pipeline.py         # fetch → chunk → store
│       └── manifest.py         # hash and fetch time of each ingested source
├── scripts/
│   └── ingest.py               # CLI entry point for ingestion
├── data/
│   └── xcode_versions.json     # seed facts (release dates unverified)
└── tests/
    └── test_agent_loop.py      # agent loop with a fake LLM
```

### Where things live

- **Swap the model provider:** set `LLM_PROVIDER`; add new ones in `app/llm/`.
- **Add a tool:** register it in `ToolRegistry._register_all()` in `app/agent/tools.py`.
- **Add a document source:** add a `Source` in `app/ingestion/sources.py`. Markdown works today; HTML sources need a parser in `pipeline.py`.
- **Change retrieval:** implement the `DocStore` protocol in `app/retrieval/store.py` and construct it in `app/main.py` and `scripts/ingest.py`.

## Configuration

Copy `.env.example` to `.env`.

| Variable | Description |
|---|---|
| `LLM_PROVIDER` | `anthropic`, `anthropic_vertex` or `gemini_vertex` |
| `ANTHROPIC_API_KEY`, `ANTHROPIC_MODEL` | Direct Claude API settings |
| `GCP_PROJECT`, `GCP_REGION` | Vertex AI project and region (auth via Application Default Credentials) |
| `VERTEX_CLAUDE_MODEL`, `VERTEX_GEMINI_MODEL` | Model IDs on Vertex; check Model Garden for what is available to you |
| `DATA_DIR` | Where chunks and facts live (default `./data`) |
| `AGENT_MAX_STEPS` | Max tool-use iterations per question |

## Running it

This project uses [uv](https://docs.astral.sh/uv/) to manage Python, the virtual environment and dependencies. [Install it](https://docs.astral.sh/uv/getting-started/installation/) first (e.g. `brew install uv`).

```bash
uv sync --extra anthropic              # creates .venv, including dev tools
cp .env.example .env                   # fill in provider settings
uv run python -m scripts.ingest        # (run from the project root)
uv run uvicorn app.main:app --reload
curl -X POST localhost:8000/ask -H 'content-type: application/json' \
  -d '{"question":"What changed between Xcode 16.4 and 26.0 for macOS compatibility?"}'
```

Pick the extras for your `LLM_PROVIDER`: `--extra anthropic` for `anthropic` and `anthropic_vertex`, or `--extra gemini` for `gemini_vertex`. To install both, pass both flags. `uv sync` makes the environment match the flags you pass, so leaving out an extra removes its packages. `uv run` keeps extra packages that are already installed, but doesn't add extras to a new environment.

Run tests with `uv run pytest`. The agent loop test uses a fake `LLMClient`, so it needs no API keys.

To change dependencies, use `uv add` / `uv remove` (with `--dev` for dev tools, or `--optional <extra>` for a provider SDK), and commit both `pyproject.toml` and `uv.lock`.

## Known limitations

- Retrieval is an in-memory keyword scorer persisted to `data/chunks.json`. It is a stand-in, not production search.
- `data/xcode_versions.json` is maintained by hand. Its release dates are unverified. Ingestion should populate it from the system requirements page.
- `diff_availability` only pulls release-note passages for the target version. Changes in intermediate versions (e.g. 16.4 → 26.0 spanning several releases) are not yet collected.
- Tool calls within one agent step run sequentially.
- The Gemini client is an untested sketch.

## Roadmap / TODO

See [`plans/roadmap.md`](plans/roadmap.md) for the phased plan: pre-run fixes, a first local run and document storage, RAG and querying, then deployment.
