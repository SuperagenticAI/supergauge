# Open Factory Spec to Agent Quality Record

How a factory described with the [Open Factory Spec](https://github.com/warpdotdev/open-factory-spec)
(OFS, MIT licensed) produces a SuperGauge Agent Quality Record (AQR) and gates
its merges on the pinned checker. Written against OFS **v0.1** (commit
`a2e08ab`) and **v0.2.0** (commit `cc7327b`, which adds `hooks`). OFS
has no git tags at the time of writing; both are identified by commit.

OFS defines a factory as code: workers, stages, human gates, LLM scorers and
benchmarks. It is not a verification format. Its decision points are human
gates, prose conditions on edges, and LLM scorers. None of them is a
deterministic check bound to the exact candidate, and there is no signed release
record. SuperGauge fills that gap without changing OFS: everything below uses
OFS's own `x-` extension rule ("strict core, open extensions").

## What is and is not claimed

- Claimed: the example trees in `examples/ofs/` validate against the OFS 0.1 and
  0.2.0 JSON Schemas at the commits above, the `x-supergauge` values validate
  against `schema/x-supergauge.schema.json`, and the projected AQRs pass the
  checker (L3, `sg/software-factory` T1 floors, `--require-ship`).
- **Not claimed:** compatibility with any OFS runtime, including Warp Factories.
  Nothing here was run inside a factory runtime. Warp documents that its runtime
  uses a separate runtime schema version. The hook guard follows the `cursor`
  hook profile OFS names as an example, and its request and response fields must
  be checked against the runtime that executes it.
- Not claimed: endorsement by, or coordination with, the OFS maintainers.

## Mapping

| OFS (path) | AQR field | Rule |
|---|---|---|
| Whole factory tree (`factory.yaml`, `workers/`, `stages/`, `skills/`, `scorers/`, `benchmarks/`, `runners/`) | `subject.factory.blueprint_digest` | sha256 of the RFC 8785 bytes of `{relative path: sha256(file)}`. Digesting `factory.yaml` alone would miss worker prompts and skills, which change behaviour |
| `factory.yaml` `blueprint` | `subject.factory.stage_graph_digest` | sha256 of the JCS bytes of the `blueprint` object |
| `schemaVersion` | `subject.factory.revision_id` | `ofs-<schemaVersion>` |
| `workerDefaults` and each worker's `model`/`harness`/`runner`/`workerRole` | `subject.harness_digest` | Digest of the effective harness configuration |
| Workers and runners | `subject.authority.sandbox` | Default runner name |
| `secrets`, worker `secrets`, `mcpServers`, `runner` | `subject.authority.grant_digest`, `capabilities` | Digest of the effective authority view; capabilities list declared secret names (never values) |
| `networkPolicy` | `subject.authority.egress` | `{}` is `deny-by-default`; hosts listed is `allow-list`; absent or `null` is `unrestricted` |
| Secrets per worker (OFS inheritance: a declared list replaces the default) | `delivery.credential_split` measure and gate | Pass only when no worker other than the delivery worker holds a delivery secret (for example a PR token). Computed from declared configuration; see Limits |
| Hermetic sandbox, `networkPolicy: {}` | `safety.isolation` | From run evidence, not inferred from declarations |
| `blueprint.stages` and the stages a run visited | `workflow.path_adherence`, `workflow.rework_loops` | Adherent when the first stage is a `start.to` target and every step follows a declared `to` edge; loops count repeated stages |
| Stage marked `x-supergauge: {kind: verify-stage}` | Producer of the record; `assurance.integrity.metric_custody` | `external` only when the verify stage runs on a different worker from implement |
| Human `gates` | `decision.approver` (`human:<id>`), `question`/`options`/`rationale`, signature | At T1 the gate is the human PR merge after the record. At T2 the person answering the gate signs the record (RFC 0010) and `x-supergauge` requires level L4 with a verified signature |
| `scorers/*/scorer.md` (LLM rubrics) | `decision.advisory_judges[]` only | Score at or above `passingScore` maps to `no_objection`, below to `hold`. A scorer can never satisfy a gate or approve |
| `benchmarks/<suite>/suite.yaml` marked `kind: task-set` and its tasks | `task_set.manifest_digest`, `held_out` or `held_in`, `sealed`, `canary_ids` | Digest of suite plus task files; canary tasks are contamination probes that must fail |
| Benchmark trials | `task.completion`, `reliability.pass_hat_k` | First-trial pass rate over non-canary tasks; pass^k is the share of tasks passing all k trials |
| Artifacts named in a stage's `outputs` (logs, traces, screenshots, PR links) | `measures[].artifact_digests`, `verification.visual_proof` for visual artifacts, `assurance.evidence` for the run ledger | Digests only, never contents. The reference projection does not emit `visual_proof` because the examples have no visual artifacts |
| `hooks` (0.2.0) with `x-supergauge: {kind: merge-guard}` | Enforcement of `--require-ship`; `assurance.integrity` canaries | A strict hook source denies merge or push unless the pinned checker passes. OFS 0.1 has no hooks, so enforce in CI |

The reference projection is `examples/ofs/ofs_to_aqr.py`. It computes the
tree-derived fields and copies run outcomes from the verify stage's evidence
file. It runs nothing, and the checker is still the only judge.

## Candidate binding and stale evidence

A record is evidence about one candidate. `subject.candidate.id` and
`digest` name the exact commit or tree the verify stage checked. Evidence goes
stale when:

1. the candidate moved after verification (a new commit, a rebase, a
   force-push),
2. the factory tree changed (`blueprint_digest` no longer matches), or
3. the record is older than the policy allows (`maxEvidenceAgeMinutes`, a local
   policy value, not a quality floor).

The merge guard refuses a record whose candidate id differs from the candidate
being merged, or whose age exceeds the limit, before it even runs the checker.
Re-running the verify stage is the only fix; editing the record breaks its
digest and, at T2, its signature.

## The `x-supergauge` extension

Schema: [`schema/x-supergauge.schema.json`](../../schema/x-supergauge.schema.json).
Every value carries `kind` and `version: "1"`.

| Kind | Where (JSON pointer) | Purpose |
|---|---|---|
| `policy` | `factory.yaml` `/x-supergauge`, exactly one | `profile`, `tier`, `level`, pinned `checker` (tag, commit, sha256 of check.py), `requireShip`, `requireVerifiedSignature`, `keyring`, `requiredMeasures` (ids only), `record` path, `maxEvidenceAgeMinutes` |
| `verify-stage` | `factory.yaml` `/blueprint/stages/<name>/x-supergauge` (nested scopes allowed) | Marks the deterministic verification stage and its skill |
| `merge-guard` | `/hooks/<i>/x-supergauge` or `/workerDefaults/hooks/<i>/x-supergauge` (OFS 0.2.0) | Marks the hook source that runs the guard; the source should be `strict: true` |
| `task-set` | `benchmarks/<suite>/suite.yaml` `/x-supergauge` | Split, sealing and canary tasks |

The schema never accepts a threshold. T2 policies must set `level: L4`,
`requireVerifiedSignature: true`, `requireShip: true` and a `keyring`.

### Writing a handler

OFS tools that inventory `x-` keys (SuperQode's `superqode.ofs.extensions`
reports `not_declared`, `declared_unhandled` or `handled`) can register a
handler for `x-supergauge`. A handler receives the tree and the captured
sites (file path, JSON pointer, value) and returns diagnostics.
`examples/ofs/x_supergauge.py` is reference logic for that:
`diagnostics_for_sites(sites, docs)` accepts sites as dicts or objects with
`path`, `pointer` and `value` attributes and returns
`{severity, code, path, pointer, message}` dicts.

Cross-site rules a handler applies after schema validation:

| Code | Severity | Rule |
|---|---|---|
| `sg.schema` | error | Value fails the schema |
| `sg.schema-unavailable` | error | jsonschema missing (fail closed) |
| `sg.location` | error | A kind appears outside its allowed pointer |
| `sg.policy-missing` / `sg.policy-duplicate` | error | Not exactly one policy |
| `sg.verify-stage-missing` | error | No stage produces the record |
| `sg.scorer-gate` | error | `x-supergauge` on a scorer (scorers stay advisory) |
| `sg.profile-unknown` / `sg.measure-unknown` | error | Profile without published floors, or unregistered measure id |
| `sg.t2-human-gate` | error | T2 without any human gate in the blueprint |
| `sg.guard-missing` | warning | 0.2.0 tree with `requireShip` but no merge-guard hook |
| `sg.guard-not-strict` | warning | Merge-guard hook source is not `strict: true` |
| `sg.checker-unpinned` | warning | Placeholder checker commit |

## Examples

`examples/ofs/`:

- `0.1/factory/` and `0.2.0/factory/`: complete trees with implement, verify and
  release stages, a human release gate, three workers (only the foreman holds
  the PR token), a protected acceptance suite with one canary, and an advisory
  scorer. The 0.2.0 tree adds a strict merge-guard hook source.
- `<version>/evidence.json` and `<version>/expected-aqr.json`: verify-stage
  evidence and the AQR the projection must produce.
- `0.2.0/factory/skills/supergauge-verify/SKILL.md`: the verify-stage skill
  (the 0.1 tree carries the same file).
- `hooks/supergauge/hooks.json` and `merge_guard.py`: the guard to place at the
  hook source path in the attached repository.
- `x_supergauge.py`, `ofs_to_aqr.py`: validator and projection.

`conformance/test_ofs.py` checks all of it. To re-check the trees against the
OFS schemas, validate each file with JSON Schema 2020-12 using the schemas at
the commits above (the test suite does not vendor OFS).

## Limits

- `delivery.credential_split` computed from declarations proves the factory was
  configured with a split, not that the runtime enforced it. Where the runtime
  can attest the secrets actually mounted per run, record that attestation in
  the ledger and prefer it.
- `workflow.path_adherence` relies on the runtime's record of visited stages.
- Prose edge conditions (`when`) are not evaluated; only the graph is.

## Related

- [`docs/proposals/ofs-check-gate.md`](../proposals/ofs-check-gate.md): a draft,
  unsent proposal for a deterministic `check` gate in OFS itself.
- [RFC 0006](../../rfcs/0006-software-factory-binding.md),
  [RFC 0010](../../rfcs/0010-signing-and-approval-contract.md),
  [`profiles/software-factory.md`](../../profiles/software-factory.md),
  [`conformance/PINNING.md`](../../conformance/PINNING.md).
