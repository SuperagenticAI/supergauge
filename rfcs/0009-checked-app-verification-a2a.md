---
rfc: 0009
title: Checked application verification coverage and A2A record exchange
status: draft
surface: spec
author: Superagentic AI
created: 2026-12-11
---

# RFC 0009: Checked application verification coverage and A2A record exchange

## Summary

Add an optional `verification` binding to the AQR and publish
`sg/app-verification@0.2`. Define reproducible coverage validation and an
independent A2A 1.0 profile for auditing/exchanging records. Implementations
reuse the existing measure identifiers.

This RFC remains a proposal. Core schema/SPEC acceptance follows GOVERNANCE.md;
the working implementation and conformance fixtures do not imply acceptance.

## Problem

The 0.1 application profile was documented but generic L2 validation did not
check required application layers. Zero-test, missing-report and preservation-only
records could claim passing verification. A separately maintained judged set
also caused disagreement about whether Quorum could back a gate.

## Proposal

An application record pins the full verification configuration, exact candidate
content and evidence manifest. `verification.required_layers` is nonempty;
`omitted_layers` states the reason for every omitted layer. These lists form
a disjoint partition of the seven supported layers.

Required layers have one measure and one gate. Passing measures carry a positive
execution count, explicit error counters, engine and artifact digests. Duplicate
IDs, missing gates and inconsistent values fail profile validation. Required
layers and omissions are claims about coverage; the relying party must approve
the pinned policy and compare its digest before release.

The canonical configuration/candidate/manifest encoding is UTF-8 JSON with sorted
object keys, compact separators, ASCII escaping, finite JSON numbers and no
duplicate keys. Producers preserve number representations when hashing via the
provided record/manifest JSON strings. Hashes are SHA-256 prefixed with `sha256:`.
Configuration digests include commands, assertions and environment values;
secret values are not copied into the public record.

A candidate manifest inventories source bytes, file modes and symlink targets.
Git-backed producers include tracked and nonignored untracked files and record
deletions. Generated report/output paths are excluded and pinned by the
configuration. Candidates must remain unchanged during checks.

## Assurance and release semantics

Profile completeness, structural conformance, artifact digest verification,
signature verification, evidence replay and release authorization are separate
checks. A local host runner must not infer independent grading, a sealed held-out
split or a replayable ledger from a successful command. Such records can report
passing checks while carrying `decision.verdict: hold` and a lower conformance
level. L2 continues to require the existing sealed/probe requirements.

Hash-based test sealing detects changes relative to a baseline. An agent-writable
baseline does not prove human authorization. Stronger custody requires an
external protected baseline and release-policy enforcement.

## Runner evidence

Command adapters produce a fresh `supergauge.layer-result/1` JSON document
with a layer discriminator and observed counters. Missing, malformed, stale,
zero-execution or mismatched-layer output fails the check. Exit zero alone
never supplies test counts. Native Playwright output must include runtime-listener
attachments for each execution result. Counter evaluation is deterministic over
the recorded evidence; test execution and coverage remain environment dependent.

## A2A binding

See `bindings/a2a/v1.md`, licensed separately under Apache 2.0.
The independent URI is `https://superqode.dev/extensions/supergauge/v1`.
It adds no methods or states. It uses core Messages/Artifacts and request
activation, and is disabled by default in the reference implementation.
It does not execute submitted code, fetch evidence URLs or grant release approval.

## Failure cases and compatibility

- Old `sg/app-verification@0.1` records can remain schema-valid but do not pass
  the checked coverage contract at L2; migrate to profile 0.2.
- Other domain profiles retain their previous schema/level rules.
- Missing coverage or unsupported profile versions fail profile validation.
- Failed application checks remain recordable as false measures and failing gates.
- Unknown optional A2A extension URIs are not silently substituted.
- Exact serialized records may use `recordJson` to survive protobuf Struct
  numeric conversion; signatures remain unverified until trusted-key validation.

## Evidence and cost

No additional model runs. Producers retain configuration/candidate inventories,
native result reports and artifact manifests. Consumers can run the conformance
vectors offline. Actual replay requires accessible evidence and the matching
toolchain.

## Alternatives considered

Keeping profile completeness outside the format permits incompatible consumers.
A new monolithic quality protocol duplicates SuperGauge. Changing existing
measure meanings is unnecessary; this revision adds evidence fields and versions
the profile. Base protocol conformance does not establish extension conformance.

## Review

Core changes require the reviewers specified in GOVERNANCE.md. Shared positive
and negative fixtures must pass in both SuperGauge and its reference implementation.
