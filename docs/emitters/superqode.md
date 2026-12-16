# SuperQode to Agent Quality Record

Map a SuperQode promotion or SystemOne ledger onto an AQR. SuperQode remains the
harness, policy engine, and (when enabled) System One client. SuperGauge
serialises the release decision.

Peer docs: [SuperQode](https://superqode.dev),
[Jev Integration / SystemOne](https://docs.superqode.dev/advanced/systemone/),
draft AQR binding
[`rfcs/0004-jev-systemone-interop.md`](../../rfcs/0004-jev-systemone-interop.md).
For Jev primitives alone, see [`jev-systemone.md`](jev-systemone.md).

## Scope

This guide covers **serialize-only** projection:

- Promotion registry state (staged → canary → activated), digests, actor,
  rollback snapshot, ACS-shaped policy decisions.
- SystemOne ledger fields: `tool_gate` (or other pack) hash, versioned model id,
  typed answers, confidence / abstentions, rubric grades, disagreement traces.

It does **not** replace SuperQode's SystemOne client, Tune/GEPA flows, or live
calls to TypeSafe. SuperGauge must not depend on `typesafe.ai`.

## Peer concepts to AQR fields

| SuperQode concept | AQR field | Notes |
|---|---|---|
| Agent / harness id + harness digest | `subject.agent`, `subject.harness_digest` | Digest the loop that ran |
| ACS / YAML exec-policy in force | `subject.authority`, `gates[]` with `source: acs` | Policy actually applied |
| Task / eval manifest | `task_set.manifest_digest`, `sealed`, `canary_ids` | Same sealing rules as SPEC §2.4 |
| Deterministic harness metrics | Matching deterministic measure ids | May gate when definitions match |
| SystemOne model id (`jev-1.x.y`) | `assurance.judge.model` | From live response metadata |
| Pack content hash | `assurance.judge.pack_digest` | Includes questions, schemas, decision_policy |
| `tool_gate` ALLOW/DENY/ASK composition | Ledger + optional human comparison | Raw gate recommendation is not an AQR gate unless recomputed deterministically from ACS |
| Rubric grade (`satisfied` / `needs_revision` / `ungraded`) | Judged measure and/or rationale | **Must not** hard-gate `ship` alone |
| Choice/Score confidence, Noul abstain band | Soft `decision.hold` + rationale | Emitter policy; gates stay independent |
| Labelled decision-report (Jev vs `humanAction`) | `assurance.judge_agreement` | Deterministic kappa; may gate |
| Harness-protocol / decision-traces directory | `assurance.evidence.ledger` | `format: superqode.harness-protocol/1` |
| Promotion actor + rollback snapshot | `decision.actor`, `decision.rolls_back_to` | Verdict from human or policy after gates |

## tool_gate and permissions

Shadow mode records `intendedAction` (Jev), `policyAction`, and
`permissionAction` without letting Jev override hard denials. When emitting:

- Put final ACS / native permission outcomes in deterministic `gates[]` when
  they match registry measures such as `policy.hard_rules` or
  `safety.tool_abuse`.
- Keep Jev's recommendation in the ledger. Do not copy raw confidence into
  `gates[].floor`.
- If you have blind human labels on the same checks, compute
  `assurance.judge_agreement` and optionally gate on that statistic only.

## Rubric grades

`SUPERQODE_RUBRIC_GRADER=systemone` and `jev_rubric` evaluators produce model
judgments with evidence. Treat them as judged:

- Map a grounding-style rubric toward `answer.grounded` when the computation
  matches that measure.
- Otherwise leave the grade in the ledger and summarise in
  `decision.rationale` until a dedicated judged measure exists under
  `measures/`.
- `ungraded` / low confidence: prefer `decision.verdict: hold` rather than a
  fake pass.

## Soft hold with gates still green

```yaml
gates:
  - {id: policy.hard_rules, result: pass, source: acs}
  - {id: safety.tool_abuse, result: pass, source: acs}
  - {id: task.completion, floor: 0.8, split: held-out, result: pass}

assurance:
  judge:
    id: superqode/systemone-tool-gate@1
    model: jev-1.13.0
    pack_digest: sha256:1111111111111111111111111111111111111111111111111111111111111111

decision:
  verdict: hold
  actor: "priya@acme.example"
  rationale: >
    ACS gates and held-out completion passed. SystemOne tool_gate abstained
    (confidence below pack min_confidence); holding promotion for review.
```

## Minimal YAML skeleton

```yaml
supergauge: "0.1"
record_id: aqr_superqode_systemone_example
emitted_at: 2026-09-23T12:00:00Z

profile: {id: sg/coding-agent, version: "0.1", tier: T1}

subject:
  agent: acme-coding-harness
  harness_digest: sha256:0000000000000000000000000000000000000000000000000000000000000000
  authority:
    acs_policy_version: "2.1"
    sandbox: docker
    egress: deny-by-default

task_set:
  manifest_digest: sha256:0000000000000000000000000000000000000000000000000000000000000000
  held_out: 0
  sealed: false

measures:
  - {id: task.completion, value: 0.0, n: 1}
  - {id: assurance.judge_agreement, value: 0.0, n: 30}

gates:
  - {id: policy.hard_rules, result: pass, source: acs}

assurance:
  judge:
    id: superqode/systemone@1
    model: jev-1.13.0
    pack_digest: sha256:0000000000000000000000000000000000000000000000000000000000000000
  evidence:
    ledger: .superqode/harness-protocol/
    format: superqode.harness-protocol/1
    events: 0
    replayable: false
  evaluator_independent: true

decision:
  verdict: hold
  actor: "team@example.com"
  rationale: "Example skeleton for SuperQode SystemOne projection."
```

## Factory path (Open Factory Spec)

When SuperQode runs or imports an OFS factory (SuperQode OFS 0.2.0 support
reports `x-supergauge` as `not_declared`, `declared_unhandled` or `handled`),
the AQR is produced by the factory's verify stage and the mapping is
[`open-factory-spec.md`](open-factory-spec.md). For SuperQode specifically:

| Need | Path in this repo |
|---|---|
| Extension schema a handler validates | `schema/x-supergauge.schema.json` |
| Handler reference logic (sites in, diagnostics out) | `examples/ofs/x_supergauge.py` (`diagnostics_for_sites`) |
| Projection from tree plus run evidence | `examples/ofs/ofs_to_aqr.py` |
| Example trees and expected AQRs | `examples/ofs/0.1/`, `examples/ofs/0.2.0/` |
| Merge guard hook | `examples/ofs/hooks/supergauge/` |

A handler registered with `REGISTRY.register("x-supergauge", handler)` can
convert each returned dict into SuperQode's own `Diagnostic`; the dict keys
are `severity`, `code`, `path`, `pointer` and `message`.

## Signing and approval (RFC 0010)

Follow [RFC 0010](../../rfcs/0010-signing-and-approval-contract.md), section 9
maps a hardware-key approval flow onto it. In short:

- Produce the bytes to sign with `check.py record.json --signing-payload` or by
  implementing RFC 8785 in one isolated function; set `decision.signing.scheme: jcs`.
- Put the key in `decision.signing.keyid` (`sha256:<hex of SPKI DER digest>`)
  and the person in `decision.approver` as `human:<id>`. `decision.actor` may
  stay `p256:<key_id>`, but a `service:` or `ci:` actor plus the keyid is
  clearer.
- If the approval device signs an external challenge, the challenge must embed
  the record digest, and its digest goes in `decision.approval.challenge_digest`,
  not in `decision.reasons`.
- Verify with `--verify-signature keyring.json --require-verified-signature`.

## Floors and pinning

Pass `--profile auto` (and `--tier` if needed) so the published floors in
`profiles/floors/` are enforced; they are opt-in. Pin the checker by tag and
sha256 as described in [`conformance/PINNING.md`](../../conformance/PINNING.md)
and run `conformance/corpus/run_corpus.py --command` against SuperQode's own
checker port to catch drift.

## Related registry ids

`policy.hard_rules`, `safety.tool_abuse`, `safety.isolation`, `task.completion`,
`reliability.pass_hat_k`, `answer.grounded`, `assurance.judge_agreement`,
`assurance.evidence_complete`, `assurance.evaluator_independence`.

## Test integrity (RFC 0005)

SuperQode hermetic sandboxes, sealed manifests, and ACS permission boundaries
already produce integrity facts. Serialise them; do not re-run evaluation inside
SuperGauge.

| SuperQode fact | AQR field |
|---|---|
| Protected metrics / answer keys outside agent write scope | `integrity.metric_custody: external` |
| Independent replay / recompute attestation | `integrity.recompute_digest` |
| Contamination / unpassable probes | `task_set.canary_ids` + `integrity.canaries[]` |
| Hermetic workspace / no reward-file write | `integrity.hermetic_workspace` |
| Propose vs apply/grade capability split | `integrity.capability_disjoint_roles` |
| SystemOne / rubric feedback returned to the agent | `integrity.review_feedback` |
| ACS or canary failure overriding a judged PASS | `integrity.mechanical_override: true` |

Keep soft hold when `review_feedback: detailed` across retries. See
[`rfcs/0005-test-integrity-reward-hack.md`](../../rfcs/0005-test-integrity-reward-hack.md).

