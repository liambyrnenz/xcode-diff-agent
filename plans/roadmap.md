# Roadmap

The path from the starter scaffold to a deployable service: get a first local run working, establish local document storage, build proper RAG and querying, then explore deployment.

Findings below are as of 2026-11-27. API and model details come from Anthropic's API reference. Nothing here has been tested against a live model.

## Phase 0: Fix before the first run

Done in code and covered by `tests/test_anthropic_client.py`, which runs the real Anthropic SDK against a mocked connection. Live behaviour will be checked by the first end-to-end run in Phase 1.

- [x] **Fix the Claude call.** The client passed `temperature=0.0`, which `anthropic` 2.14.0 doesn't accept, so both Claude clients failed before sending a request. Removed from the `LLMClient` interface; the Gemini client still uses 0.0.
- [x] **Replace the default Vertex model.** Now `claude-sonnet-5-5` in `app/config.py` and `.env.example`, replacing Claude Sonnet 4.5 (listed as retiring on 2026-11-30). Availability in your Google Cloud project and the default `us-east5` region is unverified; check it before using the Vertex route.
- [x] **Update the tool loop for Claude Sonnet 5.5.**
  - Assistant turns, including `thinking` blocks, are sent back as received.
  - The default `max_tokens` is 16,000 for the Claude clients, covering thinking and the answer.
  - Cut-off (`max_tokens`) responses are marked incomplete, and their tool calls aren't run.
  - Refused responses are deferred (see [Deferred](#deferred)).

## Phase 1: First local run, then local document storage

- [ ] **First end-to-end run.** Run ingestion, start the server, check `/health`, then ask a few questions. Start with the direct Anthropic API, which only needs a key in `.env` (calls are billed). The Vertex routes also need Google Cloud credentials. Ingestion has been tested on its own (105 chunks from both sources, unchanged on a rerun), but not through `scripts/ingest.py`.
- [x] **Make local storage safe to rerun.** Adding a document replaces what's stored for its URL, the store creates its folder if missing, and `data/chunks.json` is ignored by Git. A source removed from `sources.py` keeps its stored chunks.
- [ ] **Incremental ingestion.** Skip unchanged documents using content hashes.
- [x] **Clean up chunking.** Page metadata is removed, chunks carry the full heading path, and long sections split between paragraphs and list items, staying within 2,000 characters.
- [x] **Handle version names.** A bare major version matches its `.0` release (`26` and `26.0`) in search and facts.
- [x] **Add a second release.** The 16.4 release notes are ingested (8 chunks; 97 for 26.0). `diff_availability` still only pulls passages for the target version (see intermediate versions in Phase 2).
- [ ] **Verify the seed facts** in `data/xcode_versions.json`. On 2026-11-29, minimum macOS, Swift version, SDKs and the iOS and macOS deployment targets were checked against Apple's [system requirements page](https://developer.apple.com/xcode/system-requirements/), and four values were corrected. Still to do: verify both `release_date` values. Apple defines these deployment targets as the range supported for App Store Connect uploads.
- [x] **Hide `get_adoption_share` from the model.** The tool is no longer registered.

## Phase 2: RAG and querying

- [ ] **Build an evaluation set first.** Version-diff questions with expected answers, so changes to search and the model can be compared. Record how keyword search does before changing it; separate retrieval scoring comes when the retriever changes. See [`evals.md`](evals.md) for the approach and decisions so far.
- [ ] **RAG configuration.** RAG suits searching the documents, but not necessarily comparing across them. Decide which queries go to search and which go to structured queries: structured data for comparisons, RAG for explanations. Consider limiting the project to queries suited to RAG first, then move on to databases that support comparison queries.
  - In testing, searching "behavior change" in 26.0 returned only "New Features" and "Resolved Issues" chunks.
  - The `diff_availability` result for 16.4 → 26.0 is about 15,000 characters.
- [ ] **pgvector retrieval.** Replace `InMemoryKeywordStore` with a Postgres + pgvector implementation of `DocStore`, starting with a local database. Add storage and metadata filters (`version`, `source_type`) first, then an embedding step in ingestion and hybrid search (keyword + embeddings), checking each step against the evaluation set. Keep the `DocStore` interface unchanged so the agent and tools don't need to change. Needs an embedding model choice.
- [ ] **Expand the data.**
  - Parse the system requirements page (HTML) into `xcode_versions.json`.
  - Discover and ingest all Xcode release-note versions.
  - Add Apple Developer news (RSS), OS release notes, and Swift Evolution proposals / CHANGELOG.
- [ ] **Cover intermediate versions** in `diff_availability`.
- [ ] **Introduce LangChain.** Replace the manual code for agent handling (the agentic loop), state management, streaming, etc. Consider also LangGraph. Wait for a working baseline and evaluation set, so the two can be compared fairly.

## Phase 3: Deployment

### Reliability and observability

Check what of this exists first.

- [ ] **Make failures visible and recoverable.** Structured logging, request IDs and error-handling middleware. Include failed tool calls in `tool_trace`.
- [ ] **Retry and backoff** on model/API errors. The Anthropic SDK already retries some errors itself.
- [ ] **Cost tracking** with OpenTelemetry or something similar.
- [ ] **Run independent tool calls concurrently** with `asyncio.gather`.
- [ ] **Test suite that mocks the Anthropic client**, building on the Phase 0 test.

### Preparing to deploy

- [ ] **CI** for tests and lint, after fixing the 6 existing Ruff findings.
- [ ] **Container build.**
- [ ] **Choose a host and managed database,** and decide how to handle secrets and run ingestion. GCP would fit the existing Vertex support.
- [ ] **Reconsider the direct Anthropic SDK route.** This client shouldn't really be responsible for handling LLM usage; that should be the cloud provider's job. The direct route could be removed.

### Before exposing the service

- [ ] **Authentication and rate limiting,** including API-key auth between the app and backend.
- [ ] **Input limits.**

### When needed

- [ ] **Conversation history and streaming.** `Agent.run` already accepts `history`, so multi-turn is mostly an API-layer change (session IDs, storage). Streaming means adding a streaming method to `LLMClient` and a StreamableHTTP endpoint (see `StreamingResponse`).

## Deferred

- [ ] **Handle refused responses.** The agent doesn't check for a `refusal` stop reason, so it treats a refused response like any other: partial text can be returned as the answer, and any tool calls in it are run. Consider server-side refusal fallbacks too (beta, direct API only).
- [ ] **`get_adoption_share(version)`:** OS version uptake data relevant to an Xcode version's SDK. Needs a data source before the tool is added back.

## Done

- [x] **Introduce uv** to replace pip, venv, etc.
