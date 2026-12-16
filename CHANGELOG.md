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
- Docs: conformance exit codes corrected (`--require-ship` exits `1`, not `2`).

## 0.3.0 — 2026-12-11

- Add checked application profile 0.2 and candidate/configuration/evidence bindings.
- Enforce nonempty required coverage and recorded native result counters.
- Keep Quorum advisory and align shared checker fixtures with SuperQode.
- Publish the independent A2A audit/exchange binding v1 and its schemas.
- Add explicit checker version metadata and `check.py --version` for local validation.

This is the stable checker release bundled with SuperQode 2.38.0. The record
format remains 0.1; the checked application profile is 0.2.
