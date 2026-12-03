# Evals

How to build an evaluation set for the agent: answer quality and tool choice first, retrieval later. This expands the roadmap's Phase 2 item "Build an evaluation set first". Status as of 2026-12-03: planning only; no case file, grader or runner exists yet.

## Approach

- **Rubric-based grading.** Answers are free-form and should be shaped by the question, not copied from the notes. Each case has a list of independent yes/no points, judged by meaning. Wording is never matched.
- **Code checks wherever a check is mechanical.** Tool use, source scope and citations are checked in code. A model only judges what code can't.
- **Grade outcomes, not exact call sequences,** so a different but valid route to the answer still passes.
- **Answer quality and tool choice come first.** Retrieval is not scored in these cases (see [Retrieval](#retrieval)).

## Starting point

The starter case, moved here unchanged from the end of the roadmap:

> Input: Upgrading from Xcode 16.4 to 26.0, what are the main new features?
> Output: Must mention coding intelligence features, Playground macro, Icon Composer, UI updates, Instruments updates
> Expected sources: Xcode release notes

## Decisions so far

- **"Main" rule (first version).** For now, use the top of the release notes (its Overview) and prioritise what is specific to Xcode itself. A feature is **required** if it is something a developer actively needs to know about or act on in Xcode. Other Overview highlights are **allowed**. Corroborating "main" with developer news is a later step, so each case records its rule as a rationale to make it easy to revise.
- **This case (26.0).** Every highlight in the Overview is classified:
  - **Required:** coding intelligence features, the `#Playground` macro, the redesigned tab experience (the "UI updates") and String Catalogs, which relate to a core part of development.
  - **Allowed:** Icon Composer and Instruments (separate apps), Compilation Caching and Swift concurrency debugging (less active things for a developer to act on), and Voice Control code dictation (an optional developer feature). No penalty for mentioning these.
- **Sources.** Only documents for 26.0 should be consulted. The 16.4 notes are only expected when the question is a comparison.
- **Tools.** For this case the expected tool is `search_docs`, limited to 26.0 release notes. `diff_availability` isn't needed: it compares structured facts such as SDKs and minimum macOS between versions, not features.
- **Pass.** A case passes when **all required points** are present **and no unsupported claims** are made. An unsupported claim is anything the sources don't back, such as an invented feature or the wrong version.
- **Tool choice** is checked from `tool_trace`, which already records each tool and its arguments.
- **Adopted practice:** repeat runs and report a pass rate, calibrate the model judge against hand labels, record run metadata, and pin the documents (see below).

### Source evidence for the 26.0 case

From the Overview of the Xcode 26 release notes. Each required point should be checked against this text when the rubric is written.

- Coding intelligence: "Enhance your development workflow with coding intelligence features that help you write code, generate tests and documentation, fix errors, refactor existing implementations, and navigate codebases." followed by three bullets (coding assistant, Coding Tools, predictive code completion).
- `#Playground`: "The #Playground macro enables interactive debugging and code exploration in the preview panel."
- Tabs: "A redesigned tab experience simplifies navigation with features like in-tab navigation and pinning to keep files in focus."
- String Catalogs: "String Catalogs simplify localization with type-safe Swift symbols for direct string access, autocomplete support, and AI-generated contextual comments using on-device intelligence."
- Voice Control (allowed): "Voice Control now supports code dictation in Swift with syntax-aware recognition and automatic formatting."

The Overview is stored as two chunks under the same heading path: the coding intelligence section in one, and the "Also in Xcode 26:" list in the other.

## Checks

### Code checks (no model needed)
- **Process:** `search_docs` was called, rather than answering from memory.
- **Scope:** every `search_docs` call used version 26.0 and release-note sources, so the 16.4 notes were not consulted.
- **Citations:** the answer text includes the 26.0 release notes URL. `citations` lists everything tools returned, not only what the answer used, so check the text as well.
- **Facts:** exact values such as minimum macOS and Swift version can be checked by code.

### Judged by a model (billed)
- **Required points:** each one is present.
- **Fit to the question:** the answer responds to "main features of upgrading" rather than listing everything.
- **Unsupported claims:** nothing is stated that the sources don't back, judged against the tool output from the same run. Any unsupported claim fails the case.

## Pinning the documents

The evals depend on Apple's pages, which can be revised, so a change in score could mean the data moved. Record a content hash and fetch time for each source at ingestion, and store them with every eval result. This ties into the roadmap's incremental ingestion item, which needs the same hashes.

## Retrieval

Retrieval isn't scored in the answer-quality cases. A missed retrieval shows up as a missed rubric point, and chunk IDs change whenever chunking does. When the retriever changes in Phase 2 (pgvector, hybrid search), add a separate retrieval eval labelled by **passage**, such as "a returned chunk containing this phrase", not by chunk ID or heading alone.

## What can be set up before any billed operation

**No billing:**
- The case file format, and the 26.0 case once the open items below are answered.
- Checks that every required point's evidence exists in the pinned documents.
- Source hashes and run metadata.
- The code checks above, unit-tested against hand-written good and bad example transcripts with a fake model, as the agent loop tests already do.
- A draft judge prompt, which can be reviewed before it is run.
- The result format and pass-rate report.

**Billed (needs a model and a key in `.env` that you create):**
- Running the real agent, including repeat runs.
- Running the model judge.
- Calibrating the judge against hand-labelled real answers.

## Open items
1. **Extra `diff_availability` calls.** The tool isn't expected for this case. Is calling it anyway a failure by itself, or only a failure if the answer ends up outside the 26.0 sources? I'd suggest the second, since the facts it returns are harmless to the answer.
2. **Pinning method.** *(Come back to this.)* Is a hash enough to detect changes, or should a copy of the two documents be kept? A hash can't restore an old version. Copying Apple's pages into the repository raises size and licensing questions.
3. **Number of repeat runs.** *(Come back to this.)* Decide once the cost of a run is known.

## Order of work
1. Review this plan.
2. Write the case file, with the 26.0 case first.
3. Add the code checks and pinning, with tests.
4. Draft the judge prompt.
5. Run the agent and judge, after setting up a key.
6. Add more case types: exact facts, deprecations, ambiguous versions, and out-of-scope questions.
