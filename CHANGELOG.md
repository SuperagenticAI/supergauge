# Changelog

## Unreleased

## 0.5.0 - 2026-12-26

- Tag `checker-v0.5.0` adds an opt-in [independent browser acceptance pilot](docs/independent-acceptance.md)
  for T1 coding agents and software factories. The existing checker, profile defaults,
  record format 0.1, application profile 0.2 and A2A extension v1 remain compatible.
- `independent.py` validates a signed suite approval, producer and application
  records, a fresh verifier receipt, complete case inventory and screenshot hashes.
- `external_gate.py` checks the public certificate against trusted scheduler
  inputs and actual artifact bytes without exposing private cases.
- `rollout.py` demonstrates revision activation, revocation, single-use promotion
  and rollback in a private POSIX preview store. It has no production deployment authority.
- The new scripts require cryptography and a separately trusted verifier.
  Include them when checking the updated file manifest.

## 0.4.0 - 2026-12-16

- Checker version 0.4.0, tagged checker-v0.4.0. Collects the changes below
  (PRs #8 to #13). The record format remains 0.1.
- Checker: L3/L4 no longer accept placeholder signatures. A signature must use a
  known algorithm, decode, and have the right length; otherwise L4 fails as
  malformed. A well-formed signature is reported as present but not verified
  unless `--verify-signature` validates it, and a bare L4 is printed only then.
- Checker: add `--require-verified-signature`, `--json`, and a `signature`
  status in every report.
- Checker: malformed records and unreadable files fail with clear messages and
  exit code 3 instead of a traceback. Regression fixtures cover the SuperQode
  records `aqr_factory_l4` (string `assurance`) and `rec-nested-malformed-1`.
- Checker: L1 fails closed when `jsonschema` is not installed.
- Examples: the L4 examples now carry real signatures from committed test
  public keys (`conformance/keys/`), replacing placeholder strings.
- Checker: legacy `<alg>:<hex or base64>` signatures are decoded by trying both
  encodings and keeping only shape-valid results, so base64 that looks like hex
  is no longer mis-decoded.
- Examples: `l1-only.yaml` now reaches exactly L1 (verdict `hold`; the schema
  rejected its old ship verdict, so it reached no level), and
  `l2-agent-card-supply-chain.yaml` is renamed `l3-agent-card-supply-chain.yaml`
  because it reaches L3. A test now pins every example's level to its filename.
- RFC 0010 (draft): signing and approval contract. RFC 8785 canonical bytes,
  a DSSE option (payloadType `application/vnd.supergauge.aqr+json`), `decision.signing`
  (scheme, keyid, signer), `decision.approver` and `decision.approval`, `kind:id`
  identities, and a record digest that a human approval binds to. Legacy
  sorted-keys signatures still verify.
- Checker: `--verify-signature` accepts a key directory or JSON keyring and DSSE
  envelopes; new `--signing-payload`; reports `record_digest`, scheme, keyid,
  signer and approver; blocks release for an `agent:` approver or a human approver
  who did not sign. RFC 0010 schemes (`jcs`, `dsse`) require base64 signatures,
  removing the legacy hex-or-base64 ambiguity.
- Profiles: machine-readable tier floors in `profiles/floors/` for
  `sg/software-factory`, `sg/coding-agent` and `sg/app-verification`, with
  `schema/profile-floors.schema.json`. Presence and structure only, no numeric
  floors.
- Checker: `--profile ID|auto` and `--tier T` enforce those floors (opt-in;
  exit 1 when unmet). `sg/software-factory` T1 needs `delivery.credential_split`;
  T2 needs a `human:` approver and a verified signature.
- Conformance corpus (`conformance/corpus/`) with `run_corpus.py` for drift
  tests, `checker-files.sha256`, and `PINNING.md` (tag plus sha256 recipe).
- Examples: T2 examples now name a `human:` approver (re-signed), and two
  coding-agent examples carry the profile's mandatory gates.
- Docs: conformance exit codes corrected (`--require-ship` exits `1`, not `2`).
- Open Factory Spec adapter (OFS 0.1 and 0.2.0): mapping guide
  `docs/emitters/open-factory-spec.md`, `schema/x-supergauge.schema.json`
  (policy, verify-stage, merge-guard, task-set), example factory trees with
  expected AQRs, a verify skill, a fail-closed merge-guard hook, a handler-style
  validator and a reference projection under `examples/ofs/`. No OFS runtime
  compatibility is claimed.
- Quality agent binding v1 (draft, `bindings/quality-agent/v1.md`): a
  non-authorising MCP/A2A agent with tools `aqr_check`, `aqr_explain` and
  `aqr_profile_floor`, results that always carry `authorizationGranted: false`
  (`schema/quality-agent-result.schema.json`), an example A2A card, and a thin
  stdlib MCP server `conformance/quality_agent.py` that runs the pinned checker.
- GitHub Action `.github/actions/aqr-check` (composite): verifies the pinned
  checker files, runs `check.py`, writes a job summary and step outputs, and
  fails on unmet level, floors or `--require-ship`. Self-test workflow
  ready to move into `.github/workflows/` (`.github/actions/aqr-check/selftest/`).
- RFC 0001 mapping v2 pinned to OpenTelemetry semantic-conventions-genai
  v0.1.0 (all attributes Development, evidence pointers only):
  `invoke_workflow` folded into `gen_ai.invoke_agent.internal`,
  `gen_ai.workflow.name` replaced by `gen_ai.agent.name`; optional
  `assurance.evidence.semconv`.
- AIUC-1 pack revalidated for the Q4 2026-10-15 cut (supersedes #7) with rows
  for per-principle third-party testing, C002.4, D003.4, E016.1 and E006.2.
  New optional `assurance.third_party[]` and `assurance.model_change`, and the
  deterministic measure `reliability.model_change_regression` (forty measures,
  thirty-seven deterministic). The checker fails L2 when these blocks do not
  bind to the record.
- EU Art. 50 pack: optional `export.transparency` disclosure surfaces and
  delegation fields.
- Docs: draft, unsent proposal for a deterministic OFS `check` gate in
  `docs/proposals/ofs-check-gate.md`; SuperQode guide covers the factory path,
  RFC 0010 signing, floors and pinning.

## 0.3.0 — 2026-12-11

- Add checked application profile 0.2 and candidate/configuration/evidence bindings.
- Enforce nonempty required coverage and recorded native result counters.
- Keep Quorum advisory and align shared checker fixtures with SuperQode.
- Publish the independent A2A audit/exchange binding v1 and its schemas.
- Add explicit checker version metadata and `check.py --version` for local validation.

This is the stable checker release bundled with SuperQode 2.38.0. The record
format remains 0.1; the checked application profile is 0.2.
