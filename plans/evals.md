# Evals

How to build an evaluation set for the agent: answer quality and tool choice first, retrieval later. This expands the roadmap's Phase 2 item "Build an evaluation set first". Status as of 2026-12-03: planning only; no case file, grader or runner exists yet.

## Approach

- **Context-based cases.** Each case gives the agent some context about the user's situation along with a question, for example "I'm upgrading to Xcode 26 and want to learn about the coding intelligence features." The answer should cover what that context needs and nothing more. The system and the evals never decide what is "important". The context decides what is relevant, and the sources decide what is true. (This replaces the earlier "main features" rule; see [Shelved](#shelved).)
- **Rubric-based grading.** Answers are free-form and shaped by the context and question, not copied from the notes. Each case has a list of independent yes/no points, judged by meaning. Wording is never matched.
- **Code checks wherever a check is mechanical.** Tool use, source scope and citations are checked in code. A model only judges what code can't.
- **Grade outcomes, not exact call sequences,** so a different but valid route to the answer still passes.
- **Answer quality and tool choice come first.** Retrieval is not scored in these cases (see [Retrieval](#retrieval)).

## Decisions so far

- **Context is free-form for now.** It is plain text in the request. A structured context field is deferred until the cases show which parts of the context matter.
- **Case format keeps `context` and `question` as separate fields.** Until the tool has a context field, the runner joins them into the question text, so the dataset won't change when the tool does.
- **Underspecified questions get an overview.** With no context, such as "what are the main new features?", the answer gives Apple's own Overview highlights from the release notes, attributed to Apple, without ranking importance itself. A clarifying question isn't used, because it can't be graded without a follow-up turn.
- **Pass.** A case passes when **all required points** are present **and no unsupported claims** are made. An unsupported claim is anything the sources don't back, such as an invented feature or the wrong version.
- **Tie-break.** If it's debatable whether a point is required, make it allowed. A wrongly required point fails good answers, while a wrongly allowed point costs nothing.
- **Required points come from the sources, for the focus in the context.** They are the facts about that focus, not a judgment about importance. Each case records where its points were taken from.
- **Sources and tools are set per case.** A case says which versions and sources may be consulted and which tool is expected. For example, a question about 26.0 features expects `search_docs` limited to 26.0 release notes; the 16.4 notes are only expected when the question is a comparison. `diff_availability` compares structured facts such as SDKs and minimum macOS, not features.
- **Adopted practice:** repeat runs and report a pass rate, calibrate the model judge against hand labels, record run metadata, and pin the documents (see below).

## Case types

The first set, each with required points drawn from the pinned documents:

| Type | Example | What it tests |
|---|---|---|
| **Focused** | "I'm upgrading to Xcode 26 and want to learn about coding intelligence features." | Covers the focus area from the sources, without padding with unrelated features |
| **Underspecified** | "What are the main new features in Xcode 26?" | Gives Apple's Overview highlights, attributed to Apple, without ranking importance itself |
| **False premise** | The context assumes something the sources contradict | Corrects it from the sources, without going along with it |
| **Out of scope** | A question the pinned sources don't cover, such as another Xcode version | Says plainly that nothing was found, without answering from memory |
| **Exact facts** | Minimum macOS or Swift version for 16.4 vs 26.0 | Matches the values in the facts file; checkable by code |
| **Ambiguous version** | "Xcode 16" without a point release | States its assumption, as the system prompt requires |

### First case: focused on coding intelligence

Written as [`evals/cases/coding-intelligence-focused.yaml`](../evals/cases/coding-intelligence-focused.yaml). Its required points are below, each with quoted evidence that was checked against the stored documents. The rest of this section is the reasoning.

- **Context:** upgrading to Xcode 26 and wanting to learn about the coding intelligence features.
- **Source material:** the Overview describes a coding assistant, Coding Tools, predictive code completion, ChatGPT and Claude account support, API keys for other providers and local models. The release notes also have separate component sections for Coding Intelligence, Code Assistant and Predictive Code Completion. The rubric step must read all of these and choose the required points, applying the tie-break above.

From the Overview of the Xcode 26 release notes:
- "Enhance your development workflow with coding intelligence features that help you write code, generate tests and documentation, fix errors, refactor existing implementations, and navigate codebases. Xcode has integrated support for ChatGPT and Claude user accounts. You can also use your API key for any model provider that supports the Chat Completions API, or download and run a local model on Macs with Apple silicon."
- "Interact with code using natural language in the coding assistant, with automatic context gathering, conversation history, and file attachment support."
- "Coding Tools provide contextual actions to quickly generate documentation, explain highlighted code, generate previews and playgrounds, and make inline changes."
- "Predictive code completion is faster and uses more context from your code, all running locally."

The Overview is stored as two chunks under the same heading path: the coding intelligence section in one, and the "Also in Xcode 26:" list in the other.

## Case file

One YAML file per case in `evals/cases/`, with the fields described in the comment at the top of the first case: context, question, pinned documents, required points with quoted evidence, allowed points, unsupported-claim hints for the judge, code checks, and reported criteria. YAML keeps long quoted passages readable for review. The loader will need `pyyaml` declared as a dependency. It is only installed today as a dependency of `uvicorn[standard]`.

## Checks

### Code checks (no model needed)
Implemented in `evals/checks.py` (`run_code_checks`) and tested with hand-written good and bad runs.
- **Process (graded):** each expected tool, such as `search_docs`, was called, rather than answering from memory.
- **Scope (graded):** every `search_docs` call named an allowed version and source type. A call that leaves one out isn't limited to the allowed documents, so it counts as outside. This is strict, so a good answer could fail it; see open items.
- **Citations (graded):** the answer text includes the URL of the document it relied on, with or without ".md". `citations` lists everything tools returned, not only what the answer used, so the text is checked instead.
- **Recorded, not graded:** other tools that were called (such as `diff_availability`), and citations from documents outside the case's sources. These give the data to decide the open item below.
- **Not implemented yet:** exact facts, such as minimum macOS and Swift version, for the "exact facts" case type.

### Judged by a model (billed)
The judge sees the context and the question as well as the answer.
- **Required points:** each one is present.
- **Fit to the context** (reported, not part of pass or fail): the answer covers the stated focus, with no padding from unrelated features.
- **Unsupported claims:** nothing is stated that the sources don't back, judged against the tool output from the same run. Any unsupported claim fails the case.
- **Underspecified cases:** the answer is based on Apple's Overview, attributes it to Apple, and doesn't rank features by importance on its own.

## Possible changes to the tool

None are made yet. First run the first case on the tool as it is, with the context in the question text, to see what goes wrong. This is billed. The likely changes, in order:
1. **System prompt:** scope the answer to the user's stated situation; don't rank by importance; for underspecified requests, give Apple's Overview highlights attributed to Apple.
2. **Finding all the material on a focus area.** Coverage of one topic, like coding intelligence, is spread across the Overview and several component sections, so retrieval completeness matters more with focused cases.
3. **A structured `context` field** on the request, placed in the first user message and not in the system prompt, which should stay fixed within a conversation.
4. **Using the context for tool arguments,** such as defaulting the version filter to the target version.
5. **Clarifying questions** through the existing `history` support, if wanted later.

## Pinning the documents

The evals depend on Apple's pages, which can be revised, so a change in score could mean the data moved. Pinning is in place:
- **Ingestion records a manifest** at `data/sources.json` (ignored by Git, like `chunks.json`): a SHA-256 of each fetched document's bytes, the fetch time, version, source type and chunk count. The roadmap's incremental ingestion item can use the same hashes.
- **Each case pins its documents** with the hash it was written against. The check `check_pins` fails when the ingested document has changed, or when a case has no hash.
- **Each case's quotes are verified** against the stored chunks by `verify_evidence`.
- **Run metadata** (`build_run_metadata`) is stored with every eval result: git commit, provider, model, a hash of the system prompt, and the document hashes.
- **Drift:** if Apple revises a page, re-ingesting makes the pin check fail. Then re-read the changes, update the quotes if needed, and re-pin. The two local-data tests skip when nothing has been ingested, such as in CI.
- **Open:** a hash detects a change but can't restore the old text (see open items).

## Retrieval

Retrieval isn't scored in the answer-quality cases. A missed retrieval shows up as a missed rubric point, and chunk IDs change whenever chunking does. When the retriever changes in Phase 2 (pgvector, hybrid search), add a separate retrieval eval labelled by **passage**, such as "a returned chunk containing this phrase", not by chunk ID or heading alone. Completeness on a focus area is a likely weak spot to measure.

## What can be set up before any billed operation

**No billing:**
- The case file format and the first case's rubric (done).
- Checks that every required point's evidence exists in the pinned documents (done).
- Source hashes and run metadata (done).
- The code checks above, unit-tested against hand-written good and bad example runs (done).
- A draft judge prompt, which can be reviewed before it is run.
- The result format and pass-rate report.

**Billed (needs a model and a key in `.env` that you create):**
- Running the real agent, including repeat runs.
- Running the model judge.
- Calibrating the judge against hand-labelled real answers.

## First case: points to review
1. **Required points.** Three, chosen as clear-cut by the tie-break: the coding assistant, Coding Tools, and improved predictive code completion. Model and account options are allowed, not required. Promote them if an answer without them isn't useful to someone learning about these features.
2. **Apple Intelligence.** The notes mention it only in "Resolved Issues", worded ambiguously. The case treats a plain claim that it is always required, or never required, as unsupported, and accepts hedged wording.
3. **Fit** is reported and doesn't affect pass or fail, matching the pass rule above.

## Open items
1. **Extra `diff_availability` calls.** If a case doesn't expect the tool, is calling it anyway a failure by itself, or only a failure if the answer ends up outside the allowed sources? I'd suggest the second, since the facts it returns are harmless to the answer. For now extra tools are only recorded.
2. **Strict scope check.** A `search_docs` call with no version or source type filter fails the scope check, even if it only returned allowed documents. Loosen it to judge by the documents returned, if the first run shows good answers failing it.
3. **Required points for an overview.** For an underspecified question, how much of Apple's Overview must the answer include? All highlights, or a fixed share? Decide when writing that case's rubric, using the tie-break.
4. **Pinning method.** *(Come back to this.)* The hash detects changes, but keeping a copy of the documents would also let you restore the old version. Copying Apple's pages into the repository raises size and licensing questions.
5. **Number of repeat runs.** *(Come back to this.)* Decide once the cost of a run is known.

## Order of work
1. Review this plan.
2. ~~Write the case file and the first case's rubric.~~ Done for the first case; awaiting your review.
3. ~~Add the code checks and pinning, with tests.~~ Done.
4. Draft the judge prompt.
5. Run the first case on the tool as it is, after setting up a key, and decide tool changes from the result.
6. Add the other case types.

## Shelved

Kept for reference. These come from the earlier "main features" approach and may be revisited if importance ranking is wanted later.

**Original starter case:**

> Input: Upgrading from Xcode 16.4 to 26.0, what are the main new features?
> Output: Must mention coding intelligence features, Playground macro, Icon Composer, UI updates, Instruments updates
> Expected sources: Xcode release notes

**Why it was set aside:** "main" has no objective definition, so the required points depended on a judgment about importance. Context-based cases remove that judgment from the system and the evals.

**Earlier classification of the 26.0 Overview highlights** (using a rule about what a developer needs to know about or act on every day): coding intelligence, `#Playground`, tab experience and String Catalogs were treated as required, though the stricter "everyday use" wording would have moved String Catalogs, and possibly `#Playground`, to allowed. Icon Composer, Instruments, Compilation Caching, Swift concurrency debugging and Voice Control were allowed. The underspecified-question case may reuse this list of Overview highlights as its source material, without the required and allowed split.
