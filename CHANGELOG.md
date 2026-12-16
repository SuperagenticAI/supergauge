# Changelog

## Unreleased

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
