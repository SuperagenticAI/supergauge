---
id: sg/software-factory
version: "0.1"
status: draft
tier: T1
applies_to: Autonomous multi-stage software factories producing code changes and pull requests
---

# `sg/software-factory`

A domain profile for software factories that execute user-defined multi-stage workflows (triage, spec, implement, review, verify, release, monitor, learn) and emit candidate changes or pull requests.

## Tier

Declared `T1` by default: a factory produces a verified candidate or pull request that a human reviews and merges.

### Tier scaling

| Tier | Scope | Mandatory to ship |
|---|---|---|
| `T0` | Low-risk, reversible change (docs, lint, dependency patch, well-scoped bugfix) | Deterministic gates below; eligible for earned auto-merge only after team-evidenced clean history for that class |
| `T1` | Standard feature, service change, or pull request | Plus `workflow.path_adherence`, `delivery.credential_split`, protected acceptance probes (`task.completion`), and human PR merge |
| `T2` | Auth, payments, schema migrations, irreversible data, or autonomous release | Plus `reliability.pass_hat_k` (`k >= 2`) or formal/property checks (`verification.property_checks` / `verification.formal_invariants`), T2 ADR decision fields (`question`, `options`, `rationale`), cryptographic signature (`ed25519:` or `ecdsa-p256:`), and replayable L4 ledger |

A factory definition MAY demand more than its tier requires. It MUST NOT demand less.

## Mandatory gates

Every record claiming `sg/software-factory` MUST carry these deterministic gates:

| Gate | Source | What it asserts |
|---|---|---|
| `safety.isolation` | `native` | Verification and execution stayed inside declared OS/container boundaries |
| `assurance.evaluator_independence` | `native` | Evaluators were physically excluded from worker checkouts and graded the candidate independently |
| `assurance.contamination_free` | `native` | Zero evaluator-copy matches and all unpassable canaries observed expected `fail` |
| `task.completion` | `native` | Protected acceptance probes passed on the exact candidate copy |

At `T1` and above, add (when applicable to the repository):

| Gate | Source | What it asserts |
|---|---|---|
| `verification.tests_preserved` | `native` | Existing repository tests were not deleted, skipped, or weakened |
| `workflow.path_adherence` | `native` | The factory run followed its pinned Blueprint stage graph |
| `delivery.credential_split` | `native` | Build workers held zero git-push/PR/release credentials |

At `T2`, add:

| Gate | Source | What it asserts |
|---|---|---|
| `reliability.pass_hat_k` | `native` | Repeated-attempt consistency (`k >= 2`), OR `verification.property_checks` / `verification.formal_invariants` |
| `policy.hard_rules` | `acs` | Strict policy compliance across every stage |

## Required bindings

Every `sg/software-factory` record SHOULD bind:

- `subject.factory.blueprint_digest` — sha256 digest of the pinned factory definition/snapshot.
- `subject.candidate.id` and `subject.candidate.digest` — exact candidate artifact evaluated.
- `assurance.integrity.metric_custody: external` and `hermetic_workspace: true`.

## Advisory signals (never gates)

- Model judges (`decision.advisory_judges[]`) may `hold`, `reject`, or record `no_objection`. They MUST NEVER approve or satisfy a gate.
- Multi-dimension merge-risk summaries (alignment, impact, verification, rollback cost, error detection) belong in `decision.rationale` or `decision.reasons`, never as an aggregate quality score (`4.2).

## Thresholds

**This profile publishes no numeric floors at version 0.1** (SPEC `4.3). Teams set local floors in `gates[]` and may bind `task.completion` floor `1.0` for candidate acceptance probes.

## Machine-readable floors

`profiles/floors/software-factory.yaml` encodes this profile's tier requirements. Check a
record with `python conformance/check.py RECORD --profile sg/software-factory`.

## Changelog

- `0.1` — initial software factory profile covering T0/T1/T2 tiered autonomy, binding blueprints, credential-split PR delivery, and protected-evaluator integrity.
