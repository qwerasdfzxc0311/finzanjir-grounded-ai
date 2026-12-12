# FINZANJIR Grounded AI — Independent QA and Knowledge Core Plan
Date: 2026-12-12
Branch: ai/grounded-qa-strengthening-2026-12-12
Status: active feature-branch implementation; canonical corpus remains unchanged.

## 1. Audited repository baseline

Repository: qwerasdfzxc0311/finzanjir-grounded-ai
Baseline: main

The current repository already contains:
- canonical knowledge corpus v0.6 (project documentation reports 8,804 records);
- separately governed author profile and project-principles records;
- separate external-reference knowledge layer (`data/external_reference_knowledge_v1.json`) with 23 source-checked records from eight official/standards sources;
- multilingual intent detection, spelling normalization, morphology and script variants;
- local query expansion, BM25-style lexical retrieval, Reciprocal Rank Fusion (RRF), reranking and evidence-status filtering;
- Gemini/OpenRouter provider fallback in the current answer path;
- deterministic and extractive offline fallbacks;
- bounded conversation context (up to 12 turns) with prior assistant text excluded from factual evidence;
- question decomposition and multilingual benchmark fixtures/tests;
- separate external research endpoint and source/provenance controls.

Important verified limitation: `retrieval/hybrid.py` describes the current retriever as lexical BM25-style retrieval and sets `semantic_score=0.0`. Query expansion and typo-tolerant matching improve recall, but this is not dense-vector semantic retrieval.

The answer policy is evidence-first. Preserve evidence filtering, citations and abstention. The target is to remove dependence on hosted generative-model providers from the core answer path, not to pretend a deterministic engine is a general-purpose pretrained LLM.

## 2. Preliminary Android DEX findings

The supplied Android files were DEX bytecode plus AndroidManifest.xml, not a complete source project or complete APK asset set.

Preliminary symbols observed:
- `LocalModelBridge`
- `MemoryStore`
- a Qwen3 0.6B LiteRT-LM model-loading reference
- SQLite conversation/memory storage and FTS4-related search
- Android speech and ML Kit components.

The manifest identifies package `com.finzanjir.app`, version `3.1-unified-policy-candidate`, an Android launcher activity, INTERNET and RECORD_AUDIO permissions, and ML Kit components.

User direction confirmed on 2026-12-12: do NOT integrate Qwen, LiteRT-LM, Gemini, OpenRouter, or another pretrained external generative model as a required dependency. Study useful design patterns from such systems, but implement FINZANJIR's domain-specific answer engine using its own code, curated knowledge, deterministic algorithms and explicit evidence. The DEX is a reference for patterns only; it is not a runtime dependency.

## 3. Target: FINZANJIR-owned cognitive/answer engine

1. **Canonical Knowledge Core** — preserve source records, source IDs, status, provenance and version history.
2. **Concept and relation index** — build reviewed concept IDs, aliases, multilingual labels, domain facets, relation edges and contradiction groups from canonical records.
3. **Language Understanding Engine** — normalize Uzbek and Karakalpak Latin/Cyrillic variants, spelling errors, inflections, colloquial forms and common transliterations without overwriting original user text.
4. **Intent and question planner** — identify request type, entities, timeframe, answer format, references to prior turns and compound subquestions.
5. **Multi-path retrieval** — exact identifier/name lookup, FTS4/SQLite full text, BM25-style lexical search, curated aliases, morphology, phrase matching, concept/relation traversal and query decomposition. No downloaded embedding model is required.
6. **Evidence ranking and fusion** — combine retrieval channels with RRF or transparent weighted scoring; apply domain, source status, provenance, freshness, contradiction and confidence filters.
7. **Structured reasoning** — use explicit rules, relation traversal, constraint checks, arithmetic/date logic and evidence-linked intermediate steps. Do not present this as unrestricted human-like reasoning or a pretrained LLM.
8. **Answer composer** — construct clear natural-language answers from retrieved evidence using templates, sentence planning, comparison tables and multi-part response assembly. Every factual clause must map to supporting record IDs or be marked as inference/unknown.
9. **Memory and correction engine** — keep canonical knowledge, candidate knowledge, conversation context, user corrections and audit logs in separate stores. A user correction is a candidate until reviewed; it must not silently become authoritative knowledge.
10. **External research isolation** — if web research is used, store it as external evidence with source/date/status; it never silently becomes canonical project knowledge.

## 4. Render deployment and resource assumptions

Render's currently published Free web-service compute is 512 MB RAM, not a 500 MB model allowance and not 512 MB of persistent storage. The Free service filesystem is ephemeral, free services can spin down after inactivity and may restart, and Free web services cannot attach persistent disks. Persistent knowledge should therefore live in a managed database or another durable store, not an in-process cache or local SQLite file on the free instance.

Design for a 512 MB RAM service:
- avoid loading any LLM or large embedding model;
- keep the API process count low (start with one worker);
- stream or page corpus reads rather than loading every document into RAM;
- use SQLite/FTS or Postgres indexes for retrieval, with bounded result sets;
- use small bounded caches and request-size limits;
- run expensive corpus indexing and validation as offline/CI tasks, not at every web request;
- measure actual peak resident memory and latency before claiming compatibility.

The Git repository's file size or a 500 MB storage figure is not the same as runtime RAM. The exact linked Render service plan and its current memory metrics must be checked in the Render account before deployment changes.

## 5. Implementation sequence

### Phase A — protect and measure baseline
- Keep changes on this feature branch; do not edit or force-push main.
- Run the complete existing CI suite before changing runtime behavior.
- Save reproducible baseline metrics: answer usefulness, Recall@5/10, citation precision, unsupported-claim rate, abstention quality, language match, latency, peak RAM and provider dependence.
- Add reviewed regression prompts from real user-style Uzbek/Karakalpak spelling and follow-up patterns, with expected source IDs.

### Phase B — strengthen the internal knowledge
- Audit canonical corpus coverage against the latest FINZANJIR concept and 15-chapter source material.
- Identify missing, duplicate, contradictory, stale and weakly sourced records.
- Generate a derived concept dictionary and relation index; each entry preserves source record IDs, evidence status, provenance and review state.
- Add material only from supplied or independently verified sources. Never promote synthetic/model-generated statements to authoritative knowledge.
- Preserve the existing canonical corpus unchanged until a reviewed migration is approved.

### Phase C — improve understanding and retrieval
- Preserve original user text and create a separate normalized matching view.
- Improve Uzbek and Karakalpak language/script variants, colloquial phrasing, inflections and common typing errors.
- Add intent and answer-shape tests for definitions, workflows, comparisons, status audits, explanations and multi-part questions.
- Resolve follow-up references only from bounded user conversation context; assistant messages are context, never factual evidence.
- Add concept and relation traversal alongside lexical search; benchmark each channel independently and in combination.
- Prefer answering supported subparts and explicitly identify evidence gaps.

### Phase D — build independent answer composition
- Remove hosted LLM providers from the required/default answer path only after deterministic and extractive answer quality is tested.
- Build structured answer plans with claim-to-source mapping.
- Add response templates for definitions, step-by-step processes, comparisons, diagnostics, timelines and unknown/unsupported questions.
- Add contradiction handling, uncertainty labels and safe abstention.
- Keep any existing optional external provider disabled by default and never required for core service operation.

### Phase E — Render-safe operation
- Inspect the actual Render service plan, configured branch, deploy status, environment variable names and recent RAM/CPU metrics before changing deployment.
- Test within 512 MB RAM if the selected service is Free; avoid assumptions based on repository size.
- Keep durable data outside ephemeral service storage.
- Add health checks, bounded timeouts, rate limits, structured logs and memory/latency diagnostics.
- If the workload cannot meet limits, report the measured bottleneck and propose a minimal plan change rather than silently exceeding the budget.

### Phase F — release gates
- Run all unit, API, security, regression and end-to-end tests.
- Add at least 150–300 reviewed multilingual prompts, including unsupported and adversarial questions.
- Report failures by category; aggregate scores must not hide safety failures.
- No release claim until CI, runtime and resource checks pass.

## 6. Non-negotiable FINZANJIR boundaries

- A suspicious signal is not proof of guilt.
- A risk score is not a verdict.
- A Case is not a final decision.
- Fraud Graph relationships are not proof.
- AI is not the decision-maker.
- FINZANJIR does not independently block cards or override a bank.
- No promise of zero fraud, zero false positives or guaranteed recovery.
- No real bank/customer/card/OTP/CVV data in prompts, logs, tests or training.
- External web research never silently becomes canonical FINZANJIR knowledge.
- Preserve provenance, review state, correction history and auditability.

## 7. Current state

### Implemented on the feature branch

- Added `src/finzanjir_ai/knowledge/relations.py`: validated, deterministic index over the existing canonical `knowledge_graph.nodes` and `knowledge_graph.edges`.
- Connected the relation index to `KnowledgeIndex` when loading a canonical document.
- Added `related_concept_ids`, `related_node_labels` and `related_record_ids_for_concept` lookups.
- Traversal is directed and one-hop only; callers may filter by an explicit relation type. No transitive inference or new factual claims are generated.
- Added `tests/test_knowledge_relations.py` for graph traversal, labels, dangling-edge rejection, corpus-index integration and backward compatibility.
- Canonical source records and their statements, IDs, evidence and provenance were not modified.

### External reference knowledge added

A separate, non-canonical file `data/external_reference_knowledge_v1.json` now contains 13 source-checked records. It covers:
- Central Bank of Uzbekistan guidance on fake official profiles, OTP/social engineering, suspicious bank emails, unrecognized transactions and retained ATM cards;
- Central Bank of Uzbekistan's current 3759 regulation, including its scope/effective dates, biometric and OTP requirements, device/session controls, transaction antifraud expectations, fraud-reporting channel, evidence/log retention, online-credit fraud process and mobile-app security controls;
- O‘RQ-1125 amendments to Uzbekistan's personal-data law, including the exact data categories requiring in-country storage, cross-border transfer conditions and state-register requirements;
- FATF/INTERPOL/Egmont typologies for money-mule recruitment, small test transfers, rapid onward movement, unusual cash-out and sender/receiver institution visibility;
- PCI Security Standards Council guidance on sensitive authentication data after authorization;
- OWASP API Security Top 10 controls covering object-level authorization, authentication/property/function authorization, resource and business-flow limits, API inventory, SSRF and unsafe external API consumption.

The records are loaded into the existing runtime knowledge index by `SystemFlow.demo_knowledge_index()`. They carry `external_source_verified` and `external_reference` metadata, source URLs, publisher/date fields and provenance. They are not marked author-confirmed and do not change the canonical v0.6 record count. Their statements explicitly distinguish external guidance from FINZANJIR's own confirmed design decisions. The current LexUZ view of regulation 3759 reflects amendment 3759-1 effective 2026-11-16; its direct scope is the covered credit/payment organizations and payment-system operators, so FINZANJIR's own legal applicability must be assessed separately. Money-mule and transaction patterns are indicators for review, never proof of guilt.

### Remaining work

- Complete the graph-aware retrieval/ranking integration and ensure graph relationships are not treated as direct evidence.
- Build evidence-linked multi-part answer planning and test compound Uzbek/Karakalpak queries.
- Add more authoritative Uzbekistan-specific legal and regulator material only after source-by-source review; the current external layer is not a complete legal knowledge base.
- Run and inspect the full GitHub Actions suite; no pass result is claimed until it completes.

This remains a draft feature branch. No production deployment, Render configuration change, or canonical knowledge migration has been performed.