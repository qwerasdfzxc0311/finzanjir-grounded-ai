# FINZANJIR — Risk Event Identity and Corroboration Contract v1.0

**Status:** synthetic architecture contract implemented on the open audit branch; not merged or production-approved.  
**Machine-readable contract:** \`contracts/risk_event_identity_v1.json\`  
**Purpose:** prevent one synthetic feature bundle or an unrelated signal from being counted as independent corroborating evidence.

## 1. Identity model

The following identifiers have different meanings and must not be interchanged:

| Field | Meaning | Rule |
|---|---|---|
| \`scenario_id\` | Test-case grouping identifier | Never use as proof of a source event or as an independent evidence ID |
| \`event_key\` | Stable opaque identity for one source-event group | Canonical deduplication key; same source event always uses the same key |
| \`evidence_id\` | Opaque evidence-record identifier | One evidence ID cannot be reassigned to another event key |
| \`correlation_ref\` | Pseudonymous reference to the same subject/flow being correlated | Used only within approved scope; never expose or store raw card/account/phone/IP/GPS values |

A scoreable observation also needs source, observed time, rule version, detector version, evidence quality, recency factor, data mode and scope. In the current prototype, all such observations remain synthetic and bank-internal.

Raw PAN/full card number, account number, phone number, raw IP, GPS, CVV/CVC, OTP, PIN, password and clipboard contents are not acceptable identity/correlation values.

## 2. Deduplication semantics

The intended invariant is:

**One source-event group contributes at most once to the priority score.**

- Use \`event_key\` as the canonical event-group deduplication key.
- Preserve all evidence record IDs for traceability, but do not count multiple detector labels from one event as independent events.
- A scenario can contain multiple source events only when the fixture explicitly supplies distinct event keys.
- Do not generate event identity as \`scenario_id:signal_id\`; that manufactures apparent independence from detector labels.
- Keep the tie-break deterministic so replay and arrival order do not change the score.
- Align \`contracts/signal_registry_v1.json\`, \`contracts/signal_deduplication_v1.json\`, the scorer, observation adapter, detector API and tests before changing the current implementation.

## 3. Corroboration policy

Corroboration must be derived from an explicit per-signal policy, not from “any other detected signal in the same scenario”.

### SIG-036 — micro-transaction/card test

The ZIP's SMALL-001 mapping links the candidate to SIG-002. The small-signal explanation describes a later follow-up within a five-minute context. The proposed synthetic test policy is therefore:

- corroborating signal: SIG-002 only;
- a different \`event_key\` is required;
- the same opaque \`correlation_ref\` (same pseudonymous card context) is required;
- SIG-002 event time must be strictly after SIG-036 and no more than 300 seconds later;
- if any condition is missing, mismatched or outside the window, SIG-036 contributes zero;
- the low amount alone is never suspicious.

This is a source-derived synthetic test policy, not a calibrated detector or production rule.

### SIG-037 — beneficiary account age

The source says a new account may be lawful and account age alone is not suspicious. The exact permitted corroborating IDs, same-beneficiary correlation contract and time window are not sufficiently specified for safe scoring. Therefore SIG-037 remains suppressed until those decisions are explicitly defined and reviewed. An arbitrary signal ID must not unlock its contribution.

### SIG-039 — shared IP across multiple accounts

A shared IP can represent a household, workplace, public Wi-Fi or NAT. The source requires corroboration but does not define a complete, approved event-pair/window contract. Therefore SIG-039 remains suppressed until the permitted corroborating evidence, same pseudonymous network-token scope, time window, distinct-account proof and benign suppression rules are defined. It must never infer identity or common control from IP alone.

### Context-only signals

- SIG-038 application-language change: zero score.
- SIG-040 copy-paste beneficiary-entry context: zero score; clipboard contents must never be captured.

## 4. Scoring and Case implications

1. Candidate signals remain synthetic/shadow only.
2. An unresolved corroboration policy means zero contribution and an explicit suppression reason; it does not mean the signal was disproven.
3. Evidence quality and recency are separate from risk priority.
4. Independent-family count must not be increased by multiple labels derived from the same source-event group.
5. Threshold crossing alone is insufficient: minimum independent evidence and policy gates remain mandatory.
6. Shadow Mode must not create a Case, change payment status, alter a bank decision or create an authoritative citizen outcome.
7. No cross-bank data is used; no production source is assumed.

## 5. Reference evaluation logic

\`\`\`text
for each observation:
    validate schema, source, timestamps, scope and synthetic mode
    validate event_key and evidence_id consistency
    reject or quarantine missing/invalid identity
    group observations by event_key

for each event group:
    deduplicate signal contributions deterministically
    retain one eligible contribution at most

for each corroboration-required signal:
    load its explicit policy
    if policy is pending:
        suppress contribution with POLICY_PENDING
    else:
        require allowed signal ID
        require distinct event_key
        require same correlation_ref
        require event ordering and time window
        otherwise suppress contribution

apply evidence-quality and recency factors
apply signal-family caps
calculate priority score and uncertainty
check threshold + distinct event support + independent families
if Shadow Mode:
    record result only; do not create Case or bank action
else:
    Case may be a synthetic workflow artifact only
\`\`\`

## 6. Required tests before implementation is accepted

- Same \`scenario_id\` with multiple detected signal labels but no explicit event refs must not create multiple independent evidence items.
- Two different event keys with the same evidence ID must be rejected.
- One event key with multiple evidence IDs must contribute at most once.
- SIG-036 + SIG-001 without SIG-002 must not corroborate SIG-036.
- SIG-036 + SIG-002 with different \`correlation_ref\` values must not corroborate.
- SIG-002 before SIG-036 must not corroborate.
- SIG-002 more than 300 seconds after SIG-036 must not corroborate.
- SIG-036 with valid same-subject SIG-002 inside the window may contribute in synthetic tests only.
- SIG-037 and SIG-039 remain suppressed even if an arbitrary signal is supplied as corroboration.
- SIG-038 and SIG-040 always contribute zero.
- Missing source, timestamp, event key, evidence ID or correlation reference must abstain/suppress rather than infer.
- Reordering input events must not change the output.
- Shadow Mode must not create a Case.
- No test may use real bank/customer data or claim production validation.

## 7. Implementation order

1. Add failing tests for fake independence and arbitrary corroboration.
2. Implement explicit event/evidence identity in detector input and API.
3. Implement the SIG-036 policy only.
4. Keep SIG-037/SIG-039 suppressed until policy is complete.
5. Align registry metadata with actual deduplication semantics.
6. Run risk-specific tests, then full CI and synthetic end-to-end regression.
7. Update the implementation evidence registry only after test evidence is available.

No risk weights are changed by this contract.

## 8. Branch implementation status

The audit branch now contains the first runtime implementation of this contract:

- detector observations require explicit event/evidence references; the detector no longer fabricates `scenario_id:signal_id` identities;
- missing event identity is reported as an abstention in detector shadow evaluation;
- scorer uses the explicit SIG-036 → SIG-002 policy, same pseudonymous correlation reference, distinct event key and strict later-event ordering within 300 seconds;
- SIG-037/SIG-039 are suppressed with `corroboration_policy_pending`;
- registry scoring metadata now declares `event_key` as the deduplication key.

Full CI is pending. This branch is not merged; do not describe the runtime change as deployed or production-ready.
