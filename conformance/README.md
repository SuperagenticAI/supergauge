# Conformance

Levels are cumulative and self-asserted. An implementation states the highest
level it meets; this suite is how anyone else reproduces that claim.

```bash
pip install pyyaml jsonschema

python conformance/check.py --version
python conformance/check.py path/to/record.yaml
python conformance/check.py path/to/record.yaml --level L2   # exit 1 below L2
python conformance/check.py path/to/record.yaml --level L2 --require-ship
                                         # exit 2 unless decision.verdict is ship
```

Exit codes:

| Code | Meaning |
|---|---|
| `0` | Requested level met (or no level requested), release permitted when `--require-ship` is set |
| `1` | Below `--level`, release blocked under `--require-ship`, or `--verify-signature` failed |
| `3` | The record could not be read, is not a mapping, or is malformed (a block or id has the wrong type) |

Malformed input never produces a traceback. Each problem is printed as a
`malformed record:` line (or `error:` on stderr for an unreadable file), and
levels above L1 are reported as not evaluated.

`jsonschema` is required for L1. Without it L1 fails closed with an explicit
message instead of falling back to a weaker check, so an environment without
the dependency can never report a schema-valid record it did not validate.
`cryptography` is needed only for `--verify-signature`.

`--json` prints a single machine-readable report (levels, failures, signature
status, release blockers, exit code) and nothing else.

## What each level checks

| Level | Checked here |
|---|---|
| **L1** | Validates against `schema/agent-quality-record.schema.json`, and the digests are full sha256 values, so a placeholder is caught |
| **L2** | Gates present and none of them model-graded; held-out split sealed, sized and fingerprinted; contamination probes recorded; no ship verdict over a failing gate; every gate with a floor points at a measure the record reports |
| **L3** | `reliability.pass_hat_k` reported with k of at least 2; `evaluator_independent` asserted; where any measure is model-graded, a judge record pinning an id, a model and a human agreement statistic |
| **L4** | A well-formed signature (known algorithm, correct length, not a placeholder), a rollback target recorded, and a referenced ledger marked replayable with an event count. Reported as `L4 (signature present, not verified)` unless `--verify-signature` validates it |

## Signature status

Every report carries a signature status:

| Status | Meaning |
|---|---|
| `absent` | No `decision.signature`. L4 fails |
| `malformed` | Unknown algorithm, not hex or base64, wrong length for the algorithm (ed25519 is 64 bytes; ecdsa-p256 is 64-byte r and s or DER), or repeated placeholder bytes. L4 fails |
| `unverified` | Well formed, but no key was given. L4 is printed as `L4 (signature present, not verified)` |
| `verified` | `--verify-signature KEY` validated it. Only now is a bare `L4` printed |
| `invalid` | `--verify-signature KEY` was given and verification failed. L4 fails and the exit code is `1` |

```bash
python conformance/check.py record.yaml --verify-signature owner.pub.pem
python conformance/check.py record.yaml --level L4 --require-ship \
    --require-verified-signature --verify-signature owner.pub.pem
```

`--require-verified-signature` makes L4 count only when the signature verified,
and under `--require-ship` blocks release otherwise. Use it wherever an L4 claim
gates a release.

### Signing schemes (RFC 0010)

`decision.signing.scheme` selects the signed bytes: `jcs` (RFC 8785), `dsse`
(DSSE v1 PAE over the JCS bytes, payloadType
`application/vnd.supergauge.aqr+json`), or legacy `sorted-keys` when
`decision.signing` is absent. The checker also accepts a DSSE envelope file as
input, prints the record digest, and `--signing-payload` writes the exact bytes
to sign for emitters that sign with their own tooling.

`--verify-signature` takes a key file, a directory of keys, or a JSON keyring
that maps key ids to `kind:id` identities. `decision.signing.keyid` selects the
key; with a keyring, a key that belongs to someone other than
`decision.signing.signer` fails. A `human:` approver must be the signer, and an
`agent:` approver blocks release. Fixtures live in `fixtures/signing/` with
`expected.json`; `fixtures/jcs-vectors.json` holds RFC 8785 vectors.

`keys/` holds the public halves of the test keys that sign the L4 examples.
They exist only so the examples verify; never trust them for a real release.

## Profile floors

`--profile ID` (or `--profile auto` for the record's declared profile) also
enforces the profile's machine-readable tier floors in `profiles/floors/`.
`--tier T` raises the bar to at least that tier; the applied tier is the higher
of declared and requested, because a profile may demand more than its tier and
never less. Floors list required gates, alternative gate groups, decision
fields, approver kind, signature state and minimum level. They never carry a
numeric threshold (SPEC section 4.3). Unmet floors exit `1`.

```bash
python conformance/check.py record.json --profile auto
python conformance/check.py record.json --profile sg/software-factory --tier T1
```

For example, `sg/software-factory` T1 requires `delivery.credential_split`, and T2
requires a `human:` approver and a signature verified with `--verify-signature`.
Floors are opt-in, so existing invocations report the same levels as before.

## Conformance corpus and pinning

`corpus/manifest.json` holds golden cases (examples, malformed records, signed
fixtures and `corpus/records/`) with expected exit codes, level labels,
signature status and profile-floor results. `corpus/run_corpus.py` runs them
against this checker, a pinned copy, or another implementation via `--command`.
`checker-files.sha256` hashes every file the checker reads
(`hash_checker_files.py --check`). See [`PINNING.md`](PINNING.md) for the
tag-and-sha256 recipe emitters use, with no local paths.

## Evidence verification

The suite reads a record. It cannot see the run behind it, so several claims are
taken at face value and are only meaningful because a third party can go and
verify them against the ledger:

- Whether `sealed: true` is true. The digest proves the manifest did not change;
  it does not prove no optimizer read it.
- Whether `evaluator_independent: true` is true.
- Whether the ledger reproduces the verdict. L4 checks that a replayable ledger
  is referenced, and replaying it is the reader's job.

The L4 checks inspect the signature and ledger fields. Signature verification
and independent replay require access to keys and the referenced evidence.
The checker compares recorded minimum floors with their matching measures.
Checked app-verification 0.2 coverage is validated using `app_verification.py`.
Other profile completeness, approved-policy selection and evidence recomputation
remain the work of the release policy and evidence reviewer.

## Examples

`examples/l4-passing.yaml` reaches L4.

`examples/l3-integrity-soft-hold.yaml` is an L3-shaped soft-hold with
optional `assurance.integrity` (RFC 0005): deterministic gates pass,
judged evidence stays non-gating, and detailed review feedback triggers hold.

`examples/l2-assurance-export.yaml` shows optional `export.profiles[]`
metadata for AIUC-1 and EU Art. 50 mappings (not scores).

`examples/l3-superoptix-hardened-ship.yaml` is a hardened L2 track that
ships: deterministic gates on `output.parse_rate`,
`reliability.beats_trivial_baseline`, `reliability.pass_hat_k`,
`trajectory.valid` and `tool.correctness`, with Jev recorded as an advisory
judge carrying `assurance.judge.calibration`. It passes
`--level L2 --require-ship`.

`examples/l1-only.yaml` is schema-valid and reaches exactly L1, on purpose. It
carries an unsealed split with no held-out cases and no probes, and uses the
model-graded `answer.grounded` as a gate, so L2 fails. Its verdict is `hold`:
the schema already rejects a ship verdict over a failing gate or an unsealed
split, so such a record would not reach L1 at all. Useful as a regression
fixture when changing the checker.

`examples/l3-agent-card-supply-chain.yaml` (previously named
`l2-agent-card-supply-chain.yaml`) reaches L3: it reports
`reliability.pass_hat_k` with k of at least 2 and asserts evaluator
independence. It is unsigned, so it stops below L4.

## In CI

```yaml
- run: python conformance/check.py "$RECORD" --level L2 --require-ship --quiet
```

Pick the level your profile requires. `--quiet` suppresses the report and
leaves only the exit code. `--require-ship` requires at least L2, a recorded
ship verdict, a named actor and passing gates. A hold or reject record can meet
a conformance level while still blocking deployment.

The release system must authenticate the approver, bind the record to the
candidate artifact, enforce its profile, and verify the required evidence.
The actor field records an identity; the checker cannot authenticate it.

## Regression cases

```bash
python -m unittest discover -s conformance -p 'test_*.py'
```

`fixtures/release-policy.json` contains nine synthetic records covering ship,
hold, rejection, gate failures, sealing, probes, actor identity and recorded
floors. The test checks conformance and the deployment exit code separately.

## Pinning the checker

SuperGauge ships no package. Pin the checker by commit SHA (or, once
published, by an annotated tag such as `checker-v0.1.0`) and fetch it with the
schema, `app_verification.py`, and the measure registry beside it. `check.py` resolves
`../schema/agent-quality-record.schema.json` and `../measures/` relative to
itself; without them L1 falls back to a presence check and the judged set falls
back to a built-in floor.

Sparse checkout at a pinned revision (recommended):

```bash
SG_REV=<commit-sha-or-tag>
git clone --filter=blob:none --no-checkout https://github.com/SuperagenticAI/supergauge .supergauge
git -C .supergauge sparse-checkout set conformance schema measures
git -C .supergauge checkout "$SG_REV"
pip install pyyaml jsonschema
python .supergauge/conformance/check.py "$RECORD" --level L2 --require-ship
```

Raw files at a pinned SHA (no git needed):

```bash
SG_SHA=<full-commit-sha>
base=https://raw.githubusercontent.com/SuperagenticAI/supergauge/$SG_SHA
mkdir -p .supergauge/conformance .supergauge/schema
curl -fsSL "$base/conformance/check.py" -o .supergauge/conformance/check.py
curl -fsSL "$base/conformance/app_verification.py" -o .supergauge/conformance/app_verification.py
curl -fsSL "$base/conformance/checker-version.json" -o .supergauge/conformance/checker-version.json
curl -fsSL "$base/schema/agent-quality-record.schema.json" \
  -o .supergauge/schema/agent-quality-record.schema.json
```

This copy omits `measures/`, so the judged set uses the built-in floor and the
unregistered-measure note is skipped. Prefer the sparse checkout when you rely
on newly registered measures.

Or a git submodule pinned to the same revision:

```bash
git submodule add https://github.com/SuperagenticAI/supergauge third_party/supergauge
git -C third_party/supergauge checkout <commit-sha-or-tag>
```

A full SHA is immutable and is the strongest pin. Tags are convenient but can
be moved; if you pin a tag, record the SHA it resolved to alongside it.

## Checked application coverage

`fixtures/app-verification.json` supplies positive/negative shared vectors for
application profile 0.2. Missing evidence, zero execution, contradictory gates,
duplicate IDs and using advisory Quorum as a gate are rejected.
The checker validates recorded claims; it does not authenticate the policy
approver, fetch referenced artifacts or rerun the application.

For the optional two-record browser pilot, see [Independent browser acceptance](../docs/independent-acceptance.md).
The 0.5.0 manifest covers all three pilot entry points. Use a pinned checkout and a trusted scheduler.
