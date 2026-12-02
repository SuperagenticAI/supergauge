---
rfc: 0006
title: Software factory subject binding, candidate identity, and workflow adherence
status: draft
surface: spec
author: Superagentic AI
created: 2026-12-02
---

# RFC 0006: Software factory subject binding, candidate identity, and workflow adherence

## Summary

Extend the Agent Quality Record schema additively so multi-stage software factories can bind a record to an exact pinned factory blueprint (`subject.factory`), exact candidate change or pull request (`subject.candidate`), worker boundary provenance (`assurance.integrity`), and structured advisory verdict details (`decision.reasons`, `decision.advisory_judges[]`) without failing `additionalProperties: false` at L1. Document `ecdsa-p256:` signatures (hardware/Touch ID keys) alongside `ed25519:`.

## Problem

Software factories evaluate a specific **candidate patch or pull request** produced by a pinned **factory blueprint revision** (not only a single standalone harness). Today:

1. `subject` has `additionalProperties: false` and has no home for `factory` (blueprint/stage-graph digests) or `candidate` (candidate ID, patch digest, git tree digests, delivery target, PR reference).
2. `assurance.integrity` records `metric_custody` and `hermetic_workspace`, but has no structured home for `worker_boundary`, `evaluator_digests`, `hidden_paths`, or `boundary_flags`.
3. `decision` has no structured place for deterministic `reasons[]` or read-only `advisory_judges[]` (`hold` | `reject` | `no_objection`), pushing emitters into non-conformant top-level keys or invalid string-valued `measures[]`.

## Proposal

### 1. Optional `subject.factory` and `subject.candidate`

```yaml
subject:
  agent: acme-checkout-factory
  harness_digest: sha256:...
  code_digest: sha256:...
  factory:
    blueprint_digest: sha256:...
    revision_id: rev_2026_12_02
    stage_graph_digest: sha256:...
  candidate:
    id: cand_01JFACTORY
    digest: sha256:...
    tree_digest: 4b825dc642cb6eb9a060e54bf8d69288fbee4904
    base_tree_digest: 91a3f2...
    delivery_target: pull_request   # pull_request | local_apply | branch
    pr_ref: "acme/checkout#418"
```

### 2. Optional provenance extensions inside `assurance.integrity`

```yaml
assurance:
  evaluator_independent: true
  integrity:
    metric_custody: external
    hermetic_workspace: true
    capability_disjoint_roles: true
    worker_boundary: sanitized-worker-copy+os-sandbox-mask+tool-guard+integration-strip
    evaluator_digests:
      regression: sha256:...
    hidden_paths:
      - .superqode/evaluators/regression.json
    boundary_flags: []
```

### 3. Optional `decision.reasons` and `decision.advisory_judges`

```yaml
decision:
  verdict: hold
  actor: superqode-gauge
  reasons:
    - "model judge security-reviewer asked for a hold"
  advisory_judges:
    - id: security-reviewer
      model: claude-opus-5
      verdict: hold     # hold | reject | no_objection ONLY (never ship/approve)
```

`advisory_judges[].verdict` is strictly restricted by JSON Schema to `["hold", "reject", "no_objection"]`. An emitter attempting to record an approving judge verdict fails L1 schema validation.

### 4. Signature algorithms

`decision.signature` continues to use `<algorithm>:<encoded-signature>` (`^[a-z0-9-]+:.+$`). `SPEC.md §2.8` explicitly documents `ed25519:` and `ecdsa-p256:` (e.g., Secure Enclave / Touch ID or hardware KMS keys).

### 5. Deterministic workflow measures

Register `workflow.path_adherence` and `workflow.rework_loops` in `measures/`.

## Backward compatibility

All new fields are strictly optional. Every existing L1–L4 AQR remains valid unchanged.
