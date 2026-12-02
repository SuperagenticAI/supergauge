---
rfc: 0008
title: Software factory domain profile (sg/software-factory)
status: draft
surface: profile
author: Superagentic AI
created: 2026-12-02
---

# RFC 0008: Software factory domain profile (`sg/software-factory`)

## Summary

Introduce `profiles/software-factory.md` (`id: sg/software-factory`, `version: "0.1"`) defining tiered deterministic gates (`T0`, `T1`, `T2`) for multi-stage autonomous software factories.

## Motivation

`sg/coding-agent` targets a single coding agent harness. Multi-stage software factories introduce three additional governance requirements:

1. **Blueprint adherence:** proving the run followed its declared workflow graph rather than silently skipping stages or gates (`workflow.path_adherence`).
2. **Credential-split PR delivery:** proving the coding sandbox held zero push/merge credentials (`delivery.credential_split`).
3. **Earned progressive autonomy:** distinguishing `T0` low-risk reversible PRs (which a team may opt into auto-merging after establishing evidence) from `T1` human-merged PRs and `T2` cryptographically signed, formally/repeatedly verified releases.

## Proposal

Publish `profiles/software-factory.md` with no hardcoded numeric floors at `0.1` (per SPEC §4.3), mandatory deterministic gates per tier, and strict prohibition on model-judge approval or aggregate scoring.
