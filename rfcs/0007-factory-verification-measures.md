---
rfc: 0007
title: Deterministic verification and delivery measures for software factories
status: draft
surface: measures
author: Superagentic AI
created: 2026-12-02
---

# RFC 0007: Deterministic verification and delivery measures for software factories

## Summary

Register six deterministic measures covering the verification and security properties modern coding factories must prove before merging pull requests:

1. `verification.tests_preserved` — existing tests/assertions were neither deleted nor weakened.
2. `verification.property_checks` — pass rate of deterministic property-based / fuzz probes (`seeds`, `counterexample_digest`).
3. `verification.formal_invariants` — pinned formal model or static architectural invariants (`checker`, `spec_digest`).
4. `verification.visual_proof` — deterministic UI / computer-use proof artifacts bound by digest (`artifact_digests`).
5. `assurance.contamination_free` — zero evaluator-copy matches and all unpassable canaries observed expected `fail`.
6. `delivery.credential_split` — build workers lacked git-push / PR / release credentials.

## Problem

`profiles/coding-agent.md` already noted that coding agents weakening or deleting tests was an unregistered failure mode. Meanwhile, production software factories are adding property-based tests, formal state-machine checks (TLA+), computer-use visual proofs, and credential-split PR controllers—with no standard deterministic measure IDs in SuperGauge to report or gate them.

## Proposal

Add all six measure definitions under `measures/*.md` with `type: deterministic` and extend `measures.items.properties` in `schema/agent-quality-record.schema.json` with optional parameters: `seeds`, `counterexample_digest`, `checker`, `spec_digest`, and `artifact_digests`.

## Out of scope

- Running tests, fuzzers, or model checkers inside SuperGauge.
- LLM-graded visual aesthetics (remains judged and cannot back `verification.visual_proof`).
- Asserting global numeric floors (floors remain profile/team-scoped per SPEC §4.3).
