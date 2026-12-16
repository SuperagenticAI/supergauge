---
id: sg/app-verification
version: "0.2"
status: draft
tier: T1
applies_to: Web, API, and Mobile applications verified through real-app deterministic QA loops (UI, API, Contract/Pact, Mobile, and optional Accessibility)
---

# `sg/app-verification`

A domain profile for software delivery teams using AI coding agents (such as Claude Code, Codex, or Gemini) who require a deterministic, zero-mock verification loop before shipping web, API, or mobile changes.

## Why this profile exists

Unit tests with heavy mocking frequently pass while real user journeys, live API contracts, or mobile screens break in production. `sg/app-verification` shifts release gating to real-app verification—Browser E2E, Live API, Consumer-Driven Contract Tests (Pact/OpenAPI), Mobile E2E, and optional Human + Agent Accessibility—bound to tamper-evident artifacts.

## Flexibility

Clients enable only the layers that match their application surface (`api`, `contract`, `browser`, `mobile`, and optional `accessibility`). Every enabled layer MUST pass deterministically to emit a `ship` verdict.

## Mandatory gates (when applicable to the repository)

| Gate | Source | What it asserts |
|---|---|---|
| `verification.tests_preserved` | `native` | Existing test files and pinned contract specs were not deleted, skipped, or silently auto-healed to force a green build |
| `verification.api_contracts` | `native` | Live HTTP/GraphQL endpoints passed status, schema, auth (`401`/`403`), and zero-`5xx` checks against the running service |
| `verification.contract_tests` | `native` | Pinned consumer-provider contracts (Pact, OpenAPI diff, Protobuf) passed with zero breaking changes |
| `verification.browser_e2e` | `native` | Real Playwright or Selenium browser journeys passed with zero `pageerror`, zero `console.error`, and zero unexpected failed network requests |
| `verification.mobile_e2e` | `native` | Real XCUITest, Appium, or Android Espresso/Kotlin journeys passed on simulator/emulator/device with zero crashes |
| `verification.visual_proof` | `native` | Captured traces, screenshots, HARs, or recordings are sha256-digested and bound to the exact candidate |

## Optional gates

| Gate | Source | What it asserts |
|---|---|---|
| `verification.accessibility` | `native` | Zero critical WCAG 2.2 AA / `axe-core` violations (`human`, including target size >= 24x24px & focus visibility) and/or zero unlabeled interactive controls in the semantic ARIA tree (`agent`) |
| `verification.performance` | `native` | Load/latency checks (`k6`, Gatling, JMeter) cleared p95 latency and error-rate thresholds |
| `verification.security_scan` | `native` | Shift-left security checks (secret scan, SCA, SAST, or OWASP DAST) reported zero critical findings |

## Advisory signals (never gates)

- `assurance.quorum_review` (cross-model peer review across independent CLIs such as Claude, Codex, and Gemini) is recorded as an advisory measure and may hold a candidate for human review, but MUST NEVER satisfy a deterministic gate.
- Vision-LLM aesthetic critiques remain judged measures and MUST NEVER back a gate.

## Zero-lock-in guarantee

All underlying tests (Playwright, Selenium, Pact, pytest/httpx, XCUITest, Appium, Espresso) remain native, repo-owned code. SuperGauge records the verification outcome and artifact digests in portable YAML/JSON with no SaaS login required.

## Machine-readable floors

`profiles/floors/app-verification.yaml` encodes this profile's tier requirements. Check a
record with `python conformance/check.py RECORD --profile sg/app-verification`.

## Changelog

- `0.2` — checked coverage, native result counters, baseline/candidate/configuration and evidence bindings (draft RFC 0009).

- `0.1` — initial real-app verification profile covering Live API, Pact/Contract, Browser E2E, Mobile E2E, optional Human + Agent Accessibility, and advisory Quorum review.

## Checked coverage (0.2)

Records MUST carry the RFC 0009 `verification` binding. Required layers are
nonempty; every omitted layer has a reason. Every required layer has one
measure and matching gate. Passing measures include a positive execution count,
explicit zero-error counters, an engine and artifact digests.

Coverage is a policy claim: consumers must approve the pinned configuration and
compare the expected candidate/config digests. Structural conformance does not
authenticate the emitter or replay evidence. Local host runs cannot establish
sealed held-out tests or evaluator independence merely by returning exit zero.

Profile 0.1 records remain interpretable, but cannot claim the checked-coverage
contract at L2. New emitters use profile 0.2. No measure identifier is renamed.
