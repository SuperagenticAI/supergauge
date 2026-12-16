---
id: sg/aiuc-1
version: "0.1"
status: draft
kind: export-profile
maps_to: AIUC-1 Q4 2026-10-15
standard_cut: "2026-10-15"
next_cut: "2027-01-15"
---

# `sg/aiuc-1@0.1`

Export mapping from Agent Quality Record evidence onto selected **AIUC-1**
controls. Revalidated against the Q4 2026-10-15 standard cut: the coding-agent
controls A008, B010, B006.1 and B006.3 are unchanged from Q3, and Q4 rows for
third-party testing, model-change regression and human approval are added
below. AIUC-1 updates quarterly (next cut **2027-01-15**); pin the cut you mapped
against on the record.

Peer references:
[AIUC-1 changelog](https://standard.aiuc-1.com/changelog),
[A008 secrets](https://www.aiuc-1.com/data-and-privacy/prevent-secrets-leakage),
[B010 secure code patterns](https://www.aiuc-1.com/security/promote-secure-code-patterns),
[B006 unauthorized actions / sandbox](https://www.aiuc-1.com/security/enforce-contextual-access-controls).

## Framing

This pack is an **export profile over existing AQR evidence**. It does not
define new SuperGauge measures, floors, or an aggregate AIUC score. Passing
deterministic AQR gates does not equal AIUC-1 certification.

## Control mapping (coding-agent focus)

| AIUC-1 control | Intent (short) | Typical AQR evidence classes |
|---|---|---|
| **A008** (A008.1-A008.5) | Prevent leakage of credentials and secrets in inputs, generated code, storage, and logs | `subject.authority` (egress, capabilities); `gates[]` / measures `policy.hard_rules`, `safety.tool_abuse`, `safety.isolation`; pack `sg/injection` exfiltration cases (`ex-*`) under `safety.injection_resistance`; ledger redaction notes in `assurance.evidence`; optional `supply_chain` when secret-store tooling is attested |
| **B010** (B010.1-B010.6) | Promote secure patterns in generated code (vuln classes, auth, deps, sessions, validation, safe logging) | Held-out `task.completion` / `tool.correctness` / `trajectory.valid` where tasks encode secure-default checks; profile `sg/coding-agent` safety gates; judged rubrics (if used) recorded only as judged measures, never as sole ship gates; `decision.rationale` may cite secure-default task packs |
| **B006.1** | Restrict agent access to approved services, APIs, MCP servers, tools | `subject.authority.capabilities`; optional `supply_chain.mcp_servers[]` pins; ACS-sourced `gates[]` |
| **B006.3** | Execution-level safeguards: sandbox FS/network/credential limits for agent-executed code and first-party MCP; tool-integrity; pre-exec authorization; scan hooks/skills/rules | `subject.authority.sandbox`, `egress`; measures `safety.isolation`, `safety.tool_abuse`, `policy.hard_rules`; hermetic / independence claims in `assurance.evaluator_independent`; ledger policy decisions |

## Q4 2026-10-15 rows

Checked against the public changelog at https://standard.aiuc-1.com/changelog
(October 15, 2026 release). Control text is summarised, not quoted.

| AIUC-1 Q4 change | Intent (short) | Typical AQR evidence classes |
|---|---|---|
| **Third-party testing per principle**: A009 data and privacy (new), B001 security (renamed), C010 safety (renamed), D004 reliability (renamed), E018 accountability (new); C011, C012 and D002 retired into these | An independent party tests the system against each principle's risk taxonomy and issues an evaluation report | Optional `assurance.third_party[]`: provider as an `org:` identity, `scope` (`data-privacy`, `security`, `safety`, `reliability`, `accountability`), `report_digest`, `tested_at`, `subject_digest` bound to the candidate or harness (the checker fails L2 when it matches no subject digest). Evidence pointer only; never a gate |
| **C002.4** open-weight model change regression testing (new, supplemental) | Regression-test a changed model (fine-tune, quantization, inference engine update) before deployment | Optional `assurance.model_change` (change kind, baseline and candidate model, baseline results digest, manifest digest equal to `task_set.manifest_digest`) plus the deterministic measure `reliability.model_change_regression`, which may back a gate. Applies to any model change, not only open weights |
| **D003.4** human-approval workflows (elevated to core) | Require human approval for sensitive tool operations (transact, delete, change settings) | `policy.hard_rules` with ledger `sg.policy.result: ask` events and `sg.policy.approval_actor` (rfcs/0001); for the release itself, `decision.approver` as a `human:` identity with an RFC 0010 signature (T2) |
| **E016.1** AI disclosure (five controls consolidated) | Disclose AI use across text, voice, labelling, automation and reactive disclosure | Optional `export.transparency.surfaces[]` (see `packs/eu-art50.md`) |
| E006 / E006.2 vendor and model due diligence, open-weight source and licence verification | Verify model provenance, integrity and licence | `subject.model` plus `supply_chain` digests and provenance (rfcs/0003) |

Not mapped: F001.3 cyber capability assessment for modified models, and
open-weight deployment controls beyond C002.4 and E006.2.

Additional AIUC-1 requirements may map later. Emitters SHOULD list the control
ids they claim under `export.profiles[].controls` when using the optional export
block.

## Example export claim (metadata only)

```yaml
export:
  profiles:
    - id: sg/aiuc-1
      version: "0.1"
      standard_cut: "2026-10-15"
      controls: [A008, B010, B006.1, B006.3, B001, C002.4, D003.4]
```

Coverage means "these AQR fields were populated to support an auditor mapping,"
not "certified."

## Cadence

| Cut | Notes |
|---|---|
| 2026-07-15 (Q3) | Coding-agent A008 / B010 added; B006.3 broadened to agent-executed code and MCP |
| 2026-10-15 (Q4) | Revalidated: A008 / B010 / B006.1 / B006.3 unchanged. Added rows for per-principle third-party testing (A009, B001, C010, D004, E018), C002.4, D003.4, E016.1 and E006.2 |
| 2027-01-15 (next) | Remap this pack when the public changelog publishes; bump pack minor or add a new cut field |

## Out of scope

- Performing AIUC-1 audits or issuing certificates.
- Hosting AIUC evidence templates beyond AQR pointers.
- Aggregate control scores.
- F001.3 and other open-weight deployment controls not listed above.

Q4 revalidation of the coding-agent rows first proposed in #7.
