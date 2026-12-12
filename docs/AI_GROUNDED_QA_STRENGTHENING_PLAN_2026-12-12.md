# FINZANJIR Grounded AI — QA and Knowledge Strengthening Plan
Date: 2026-12-12
Branch: ai/grounded-qa-strengthening-2026-12-12
Status: audited baseline and implementation plan; runtime changes are not yet claimed.

## 1. Audited repository baseline

Repository: qwerasdfzxc0311/finzanjir-grounded-ai
Baseline: main

The current repository already contains:
- canonical knowledge corpus v0.6 (the project documentation reports 8,804 records);
- separately governed author profile and project-principles records;
- multilingual intent detection, spelling normalization, morphology and script variants;
- local query expansion, BM25-style lexical retrieval, Reciprocal Rank Fusion (RRF), reranking and evidence-status filtering;
- grounded answer generation with Gemini/OpenRouter provider fallback;
- deterministic and extractive offline fallbacks;
- bounded conversation context (up to 12 turns) with prior assistant text excluded from factual evidence;
- question decomposition and multilingual benchmark fixtures/tests;
- separate external research endpoint and source/provenance controls.

Important verified limitation: `retrieval/hybrid.py` explicitly describes the current retriever as lexical BM25-style retrieval and sets `semantic_score=0.0`. The existing pipeline is therefore not yet a dense-vector semantic retrieval system. Query expansion and typo-tolerant matching improve recall, but they do not constitute semantic embeddings.

The answer policy is intentionally evidence-first. Deterministic answers are restricted to a small governed allowlist; other project questions should use grounded generation or abstain. This must be preserved.

## 2. Preliminary Android DEX findings

The supplied Android files are DEX bytecode plus AndroidManifest.xml, not a complete source project or complete APK asset set.

Preliminary symbols observed in the DEX analysis include:
- `LocalModelBridge`
- `MemoryStore`
- a Qwen3 0.6B LiteRT-LM model-loading reference
- SQLite conversation/memory storage and FTS4-related search
- Android speech and ML Kit components.

The manifest identifies package `com.finzanjir.app`, version `3.1-unified-policy-candidate`, an Android launcher activity, INTERNET and RECORD_AUDIO permissions, and ML Kit components.

A model-loading reference inside DEX does not prove that the model weights are bundled, downloaded successfully, or usable offline. The complete APK/assets and model file are still needed to verify this. DEX bytecode must not be copied into the Python service as if it were a Python library.

## 3. Integration boundary

Use the Android implementation as a design and runtime reference, not as a binary dependency.

Target architecture:

1. **Shared canonical knowledge** — preserve the existing v0.6 corpus and source IDs; never silently rewrite canonical facts.
2. **Derived concept dictionary** — build a versioned, reviewable index from canonical records, aliases, concept IDs, facets, languages and provenance.
3. **Hybrid retrieval** — retain exact lexical retrieval for IDs, names and legal terms; add an optional multilingual semantic retriever only after it beats the baseline on held-out FINZANJIR tests.
4. **Evidence fusion** — combine retrieval candidates with RRF; apply domain, evidence-status, freshness and contradiction filters before answer generation.
5. **Answer planning** — identify language, intent, requested answer shape, entities and multi-part subquestions; answer supported parts and state exact evidence gaps.
6. **Grounded composition** — cite only retrieved allowlisted record IDs; separate confirmed facts, author statements, proposals, prototype status, external research and unknowns.
7. **Mobile local model adapter** — expose a provider-neutral adapter contract so an Android client can optionally use LiteRT-LM/Qwen3 locally. The model may explain only the evidence supplied to it; it cannot create project facts or make risk/bank decisions.
8. **Memory separation** — keep canonical knowledge, candidate knowledge, current conversation, personal memory, archives and provenance as separate stores. FTS4 mobile memory is not a replacement for the canonical project corpus.

## 4. Implementation sequence

### Phase A — Protect and measure the baseline
- Keep changes on this feature branch; do not edit or force-push main.
- Run the complete existing CI suite before changing runtime behavior.
- Save a reproducible baseline for answer quality, retrieval Recall@5/10, citation precision, abstention, language match, latency and provider status.
- Add regression prompts from actual user-style Uzbek/Karakalpak misspellings and follow-up questions, with expected source IDs.

### Phase B — Strengthen project knowledge
- Audit canonical corpus coverage against the current FINZANJIR concept and 15-chapter source material.
- Identify missing, duplicate, contradictory, stale and weakly sourced records.
- Generate a derived concept dictionary from existing records; each concept must preserve source record IDs, evidence status, provenance and review status.
- Add missing material only from supplied or independently verified sources. Do not promote synthetic or model-generated statements to authoritative knowledge.
- Preserve the existing canonical corpus unchanged until a reviewed migration is approved.

### Phase C — Improve question understanding
- Keep original user text unchanged and create a separate normalized matching view.
- Improve Uzbek Latin/Cyrillic and Karakalpak Latin/Cyrillic variants, colloquial phrasing, inflections and common typing errors.
- Add intent and answer-shape tests for definitions, workflows, comparisons, status audits, explanations and multi-part questions.
- Resolve follow-up references only from bounded user conversation context; assistant messages remain untrusted context, never evidence.
- Prefer answering supported subparts over refusing an entire mixed question.

### Phase D — Evaluate semantic retrieval
- Benchmark a multilingual embedding candidate such as BGE-M3 or multilingual E5 against the current lexical baseline.
- Do not add a large model dependency or download weights by default.
- Use a pluggable adapter and explicit model/version/checksum configuration.
- Fuse dense and lexical results with RRF; rerank and evidence-filter after fusion.
- Accept the semantic path only if it improves held-out recall and answer usefulness without increasing unsupported claims or citation errors.

### Phase E — Mobile LiteRT-LM integration
- Obtain the complete APK/source/assets and verify the actual LiteRT-LM runtime, model artifact, tokenizer, model license, download behavior and offline behavior.
- Define a provider-neutral mobile interface for prompt, bounded evidence context, structured answer, citations and failure status.
- Keep the model optional and replaceable; app remains usable if the model is absent or too large for the device.
- Do not send bank/customer identifiers or real financial records to hosted models.

### Phase F — Release gates
- Run all unit, API, security, regression and end-to-end tests.
- Add at least 150–300 reviewed multilingual prompts, including unsupported and adversarial questions.
- Report failures by category; do not use a single aggregate score to hide safety failures.
- No release claim until CI and runtime checks pass.

## 5. Non-negotiable FINZANJIR boundaries

- A suspicious signal is not proof of guilt.
- A risk score is not a verdict.
- A Case is not a final decision.
- Fraud Graph relationships are not proof.
- AI is not the decision-maker.
- FINZANJIR does not independently block cards or override a bank.
- No promise of zero fraud, zero false positives or guaranteed recovery.
- No real bank/customer/card/OTP/CVV data in model prompts, training or synthetic tests.
- External web research never silently becomes canonical FINZANJIR knowledge.
- Preserve provenance, review state, correction history and auditability.

## 6. Current state after this commit

This commit records the audited baseline and a safe integration sequence only. It does not claim that semantic embeddings, LiteRT-LM integration, a new knowledge corpus, or runtime answer improvements have already been implemented.
