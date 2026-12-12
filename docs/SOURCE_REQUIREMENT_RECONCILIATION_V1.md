# FINZANJIR — Source-to-Architecture Reconciliation v1.0

**Snapshot date:** 2026-12-12  
**Branch:** `audit/source-requirement-reconciliation-v1`  
**Purpose:** reconcile the supplied FINZANJIR ZIP corpus and the current repository implementation before changing the risk algorithm.  
**Status:** engineering audit; not a legal approval, bank integration, independent validation, or production acceptance.

## 1. Source authority and separation

The following ZIP documents are treated as the source basis. Their original terminology and boundaries are preserved:

| Source document | Architectural use | Boundary |
|---|---|---|
| `FINZANJIR_KONSEPSIYA_V14.pdf` | Core concept, purpose, operating principles, chapter 10 SINBAD/ATMOS observations | Does not by itself prove an implementation or partner relationship |
| `FINZANJIR_Signal_Reyestri.docx` | 15 original signals SIG-001…SIG-015 and three illustrative rule combinations | Weights and example scores require bank/expert validation |
| `FINZANJIR_Kichik_Signallar.docx` | Ten small-signal examples and illustrative combinations | Several are subconditions/context, not independent signals |
| `FINZANJIR_Ilgor_Signallar.docx` | Six advanced mobile/device observations | Explicit future FINZANJIR 2.0 scope; not active |
| `FINZANJIR_16_QATLAM_CHUQUR_TUSHUNTIRISH_V3_TUZATILGAN.docx` | Meaning and intended controls of the 16 canonical layers | Layer description is not implementation evidence |
| `FINZANJIR_16_QATLAM_TALABLAR_VA_SINOVLAR_REYESTRI.pdf` | Layer acceptance requirements and tests | Acceptance requires reproducible evidence |
| `FINZANJIR_BANK_INTEGRATSIYA_XAVFSIZLIK_AVTOMATLASHTIRISH_TEXNIK_ARXITEKTURA_.pdf` | Bank integration, security, automation and authority boundaries | Integration is conditional on bank agreement and lawful access |
| `FINZANJIR_QOSHIMCHA_AMALIY_TALABLAR.pdf` and the FDP/false-positive/citizen-safety DOCX files | Data contracts, roles, Case workflow, privacy, operations, tests and pilot gates | Requirements do not mean the controls already exist |

The separate Notion engineering decisions supply the proposed SIG-016…SIG-035 candidates and the 100-point synthetic/shadow scoring proposal. These are engineering additions, not text silently attributed to V14.

## 2. Signal catalogue reconciliation

The repository's 40 IDs must be interpreted as a versioned engineering catalogue, not as 40 independently approved fraud indicators.

| Range | Count | Origin | Correct status |
|---|---:|---|---|
| SIG-001…SIG-015 | 15 | ZIP Signal Registry v1.0 | Legacy concept signals; implementation still requires source, legal and validation gates |
| SIG-016…SIG-035 | 20 | Separate Notion engineering proposal | Candidate signals; not ZIP advanced signals and not production-approved |
| SIG-036…SIG-040 | 5 | Mapping of selected small-signal examples | Candidate/context mappings; some require corroboration and some must score zero |
| Advanced mobile observations | 6 | ZIP Advanced Signals document | Future 2.0 proposal; excluded from the 40-ID registry |

### 2.1 Ten small-signal mappings

| Source example | Canonical mapping | Scoring interpretation |
|---|---|---|
| SMALL-001 micro-transaction/card test | SIG-036 with SIG-002 and later transaction context | SIG-036 alone must not score; corroboration and event sequence are required |
| SMALL-002 very short session | SIG-011 | Subcondition; no duplicate independent score |
| SMALL-003 first transfer after password reset | SIG-012 | Subcondition; no duplicate independent score |
| SMALL-004 beneficiary account age | SIG-037, related to SIG-004/SIG-013 | Candidate; account age alone is not suspicious; corroboration required |
| SMALL-005 repeated amounts below limit | SIG-005 | Subcondition; no duplicate independent score |
| SMALL-006 application language change | SIG-038 | Context only; zero score |
| SMALL-007 many accounts using one IP | SIG-039, related to SIG-014/SIG-008 | Candidate context; corroboration required; household/work NAT is benign counter-evidence |
| SMALL-008 copy-paste beneficiary entry | SIG-040 | Context only; zero score; clipboard contents must never be collected |
| SMALL-009 activity outside usual time | SIG-010 | Subcondition; no duplicate independent score |
| SMALL-010 phone-number change/SIM-swap context | SIG-034, related to SIG-012/SIG-006 | Same source event contributes once; phone-number value is not required |

The remaining small-signal examples are not to be converted into additional score-bearing IDs merely to reach a target count. Alias/subcondition mappings must not create duplicate evidence.

### 2.2 SINBAD and ATMOS

V14 chapter 10 treats SINBAD and ATMOS as independently observed external examples and research prompts. They are not established partners, proven illegal entities, or ready-made fraud indicators. Their observations must remain in a research-only validation path:

**observation/source → provenance check → testable hypothesis → alternative explanations → lawful purpose and minimisation → sample/time period → reproducible method → data-quality/repeatability check → FP/FN and impact analysis → privacy/security/legal review → authorised expert decision → versioned status and monitoring.**

No SINBAD/ATMOS name, route or association may directly add risk points or trigger a Case.

## 3. Canonical end-to-end architecture

The implementation must preserve the following order. A downstream stage must not erase uncertainty or bypass an upstream gate.

1. **Authorised intake:** accept only fields in an approved data contract; reject prohibited credentials and unsupported fields; attach source identity, event time, ingestion time, schema version and correlation identifiers.
2. **Provenance and integrity:** retain source, collection method, authentication state, transformations and integrity metadata. A hash chain is tamper-evident bookkeeping, not proof of source authenticity.
3. **Data-quality gate:** validate schema, required fields, timestamps/time zones, duplicates, conflicting values, freshness, entity references and completeness. Missing data is unknown, not a negative signal.
4. **Normalisation:** standardise time, amount/currency, event type and pseudonymous entity references while retaining original values and transformation lineage.
5. **Feature extraction:** derive only documented features from authorised fields; record method, source fields, window, missingness and feature version.
6. **Indicator evaluation:** run only versioned rules in the permitted mode. Store rule ID/version, inputs, window, threshold, outcome, limitations and status.
7. **Cross-Match / transaction-chain correlation:** correlate only within lawful scope and supported identifiers; retain edge type, event provenance, time and alternative explanations.
8. **Fraud Graph context:** display explainable links. Shared IP/device/phone and graph paths are investigation leads, not proof of common control or wrongdoing.
9. **Risk and uncertainty:** combine eligible evidence with a versioned method; expose contributions, evidence quality, missing inputs, uncertainty and limitations. Score is a prioritisation value, not probability.
10. **Case candidate gate:** require threshold plus independent evidence and policy conditions; record why opened, what contributed and what remains unestablished.
11. **Human review:** provide evidence/provenance, benign explanations, uncertainty, correction and appeal paths; record actor, reason, time and version.
12. **Bank-authorised action:** hold, decline, release, freeze or reversal remains exclusively within the bank's authorised systems and personnel. FINZANJIR records the bank response; it does not claim to execute it.
13. **Outcome feedback/governance:** distinguish confirmed, not substantiated, unresolved and corrected outcomes. Rule changes require approval, versioning, regression tests and rollback.
14. **Monitoring/harm review:** monitor drift, FP/FN, appeal/correction, latency, availability and unintended harm; disable or roll back a rule when approved conditions fail.

## 4. Repository implementation evidence snapshot

The following is based on the current `main` branch source inspected for this audit.

| Area | Current repository evidence | Status / limitation |
|---|---|---|
| Signal catalogue | `contracts/signal_registry_v1.json`, `src/finzanjir_ai/risk/registry.py` | 40 IDs represented; candidate catalogue is not production approval |
| Detector rules | `contracts/signal_detector_rules_v1.json`, `src/finzanjir_ai/risk/detectors.py` | 40 synthetic-only, bank-internal candidate rules; legal gate remains unverified |
| Small-signal mapping | `contracts/signal_deduplication_v1.json` | 10 examples mapped; alias/context and duplicate-score policies recorded |
| Scoring | `src/finzanjir_ai/risk/scoring.py` | Additive weighted priority score with evidence-quality and recency multipliers, family caps, event deduplication, minimum support and threshold |
| Observation adapter | `src/finzanjir_ai/risk/observations.py` | Synthetic-only; validates shape/scope but does not authenticate a bank source |
| Transaction pipeline | `src/finzanjir_ai/risk/pipeline.py` | Synthetic-only; shadow mode suppresses Case creation; non-shadow demo Case remains a synthetic workflow, not bank action |
| Layer traceability | `contracts/requirements_traceability_v1.json`, `contracts/layers_v2.json` | All 16 layers remain PARTIAL; no layer is accepted as complete |
| API | `src/finzanjir_api/app.py` | Prototype endpoints; no production bank connector or cross-bank permission |
| Tests | `tests/test_multi_signal_scoring.py`, `tests/test_synthetic_signal_detectors.py`, related risk/API tests | Synthetic regression coverage only; not independent or real-bank validation |

### 4.1 Current synthetic scoring proposal

The current engineering proposal is:

- contribution = base weight × evidence quality × recency factor;
- cap contributions by signal family before summing;
- deduplicate repeated source events;
- require at least two independent families and two unique evidence items;
- default escalation threshold = 75 on a 0–100 priority scale;
- Shadow Mode defaults to true and must not change Case, payment, bank status or authoritative citizen decision.

These are engineering/shadow parameters, not calibrated probabilities or bank-approved thresholds.

### 4.2 Contract/code discrepancies requiring correction

1. **Deduplication key mismatch:** the registry JSON describes `deduplicate_by: evidence_id`, while the scorer groups contributions by `event_key`. The intended canonical identity must be made explicit and kept consistent across contract, code, tests and API.
2. **Synthetic scenario evidence independence:** the detector currently creates a separate `event_key` and `evidence_id` for every detected signal using `scenario_id:signal_id`. Multiple detections from one supplied feature bundle can therefore be counted as separate evidence items and independent families even though the bundle may represent one observation/source snapshot. Distinct evidence must be explicit, not manufactured from signal IDs.
3. **Corroboration is too broad:** the detector currently attaches all other detected IDs in the same scenario as corroborating IDs. The scorer checks that another event has one of those IDs, but there is no per-signal allowed-pair policy, shared subject/correlation reference, or signal-specific time-window validation. This can allow an unrelated detector in the same scenario to corroborate SIG-036/037/039.
4. **Risk-band provenance:** V14 does not prescribe fixed numeric band boundaries. It gives illustrative values such as 87/100 HIGH and a separate worked example of 70/100, while stating that weights and thresholds require pilot ground-truth, FP/FN analysis and calibration. The later Notion engineering proposal defines synthetic/shadow bands 0–19 observe, 20–39 low priority, 40–59 medium, 60–74 enhanced analysis, 75–89 high priority and 90–100 critical; current code follows the latter. This is a separate engineering proposal, not an original V14 banding. It must remain labelled synthetic/shadow and be explicitly versioned.
5. **Candidate status enforcement:** candidate signals may contribute only when score-eligible and their policy gates are satisfied in synthetic/shadow mode. The API and pipeline must continue to reject real data and must not allow a candidate rule to become production-enabled solely because its score is eligible in the synthetic registry.
6. **Source trust:** `source` strings and synthetic evidence metadata are not source authentication. Production use requires authenticated source identity, approved data contract and bank-side verification.

### 4.3 Immediate algorithm correction order

Before changing weights or adding indicators:

1. Define canonical event/evidence identity and align the JSON contract, observation adapter, scorer and tests.
2. Require explicit event/evidence references for each independent observation; never generate independence from `scenario_id:signal_id`.
3. Define a source-grounded corroboration policy per signal, including allowed corroborating signal IDs, subject/correlation scope, event-time window and benign counter-evidence. If the source does not define a value, keep the rule in `INSUFFICIENT_POLICY`/research state rather than inventing one.
4. Enforce corroboration only across distinct, provenance-bearing events in the same permitted subject/transaction context and required time window.
5. Keep aliases/subconditions from receiving duplicate contributions; keep SIG-038 and SIG-040 at zero.
6. Keep SIG-036, SIG-037 and SIG-039 suppressed until their own corroboration requirements are met.
7. Reconcile V14 risk bands with the later synthetic/shadow bands through an explicit versioned product decision.
8. Add deterministic tests for unrelated-signal corroboration, same-scenario fake independence, out-of-window events, wrong subject, duplicate source event, missing provenance, benign counter-evidence and threshold boundaries.
9. Re-run the complete test suite and live synthetic end-to-end checks; record commit, dataset, expected/actual and test date.

## 5. Canonical 16-layer mapping

The names below preserve the ZIP's canonical layer vocabulary. The implementation evidence registry currently marks all 16 layers PARTIAL.

| Layer | Required architecture responsibility | Key current gap |
|---|---|---|
| L01 Evidence & Data Provenance | Source, time, collection method, transformation and integrity trace | External source authentication/signature and production evidence storage |
| L02 Data Quality & Reliability | Missing, stale, duplicate, conflicting, out-of-order and schema quality checks | Source-specific freshness and schema-drift monitoring |
| L03 Risk & Uncertainty | Explainable score, evidence quality, uncertainty and counter-evidence | Independent calibration and validated uncertainty |
| L04 Human Oversight & Correction | Reviewer authority, correction, appeal, second review | Production identity/RBAC and operational appeal workflow |
| L05 Rule & Model Governance | Versioned rules, approval, staged rollout, rollback | Separation of proposer/approver and durable approval audit |
| L06 Data Disclosure & Sharing Control | Purpose-limited access and disclosure controls | Authenticated bank role, DLP and approved sharing agreements |
| L07 Automation Safety & Control | Kill switch, circuit breaker, no unauthorised bank action | Durable distributed control and incident integration |
| L08 Transaction Chain & Case Correlation | Event identity, chain reconstruction and Case links | Replayable graph/chain reconstruction and cross-bank legal gate |
| L09 Citizen Transparency & Appeal | Clear status, reasons, correction and appeal | Authenticated citizen access and service workflow |
| L10 Privacy & Data Lifecycle | Minimisation, retention, deletion and encryption | Durable retention/deletion and key management |
| L11 Security Incident Response | Incident record, response, forensic trace and recovery | Approved runbook, owner and drills |
| L12 Knowledge Governance & AI Reliability | Source-grounded answers, provenance, abstention and knowledge approval | Independent multilingual/adversarial evaluation and drift monitoring |
| L13 Testing & Independent Evaluation | Reproducible tests and external evaluation | Independent evaluator and labelled-outcome assessment |
| L14 Bank Integration Readiness | Bank-approved contracts, sandbox and controlled adapter | Bank agreement, lawful purpose and accepted sandbox |
| L15 Performance & Capacity Management | Load, latency, resilience and capacity | Repeatable production-like load/soak and SLO evidence |
| L16 Impact & Harm Reduction | FP/FN, appeals, fairness and prevented-harm outcomes | Lawful pilot baseline and independent impact evaluation |

## 6. Non-negotiable safety invariants

- Signal ≠ proof; risk score ≠ probability or guilt; Case ≠ final decision; Fraud Graph ≠ proof.
- AI is not the decision-maker.
- FINZANJIR does not block, freeze, reverse or release payments.
- Cross-bank data remains disabled until a separate lawful agreement, authorised actor, purpose and technical control exist.
- No CVV/CVC, OTP, PIN, password, private key, full card number or clipboard content is collected or stored.
- Missing data is unknown, not evidence of safety.
- SINBAD/ATMOS remain research-only.
- Advanced six signals remain future 2.0 proposals.
- Synthetic tests do not prove bank readiness.
- A requirement is not COMPLETE until its acceptance criteria have reproducible evidence.

## 7. Next work item

**Next single implementation task:** correct synthetic detector evidence identity and corroboration semantics without changing weights. First add explicit tests that expose fake independent evidence and unrelated corroboration; then implement the minimum source-grounded event identity contract on a separate branch. Do not merge to `main` or change Render configuration as part of this audit.

### 4.4 Audit-branch correction under test

The open audit branch now implements the first event-identity/corroboration correction described above. Detector-derived observations require explicit opaque `event_key` and `evidence_id` references; without them, a detected feature is reported but not scored. The scorer uses `event_key` for deduplication and the source-grounded SIG-036 policy only. SIG-037 and SIG-039 remain suppressed pending complete policies. This change is under GitHub Actions validation and is not yet merged.
