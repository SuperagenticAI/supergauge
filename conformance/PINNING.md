# Pinning the checker and running the corpus

Emitters (SuperQode, other factories, CI systems) should run the real
`conformance/check.py` from a pinned tag rather than re-implementing it. When an
emitter does keep its own implementation, it should run the conformance corpus
against it, so that drift shows up as a failing test instead of a field report.

No package is published. The pin is a git tag plus a commit sha plus file
hashes.

## 1. Pin

Record three values in your repository (for example in `supergauge.lock` or CI
variables):

| Value | Example | Where it comes from |
|---|---|---|
| `SG_TAG` | `checker-v0.5.0` | The release tag |
| `SG_COMMIT` | 40-hex sha | `git ls-remote https://github.com/SuperagenticAI/supergauge refs/tags/$SG_TAG^{}` |
| `SG_CHECK_SHA256` | 64-hex sha | `sha256sum conformance/check.py` at that commit |

## 2. Fetch and verify (CI, no local paths)

```bash
set -euo pipefail
git clone --quiet --depth 1 --branch "$SG_TAG" \
  https://github.com/SuperagenticAI/supergauge "$RUNNER_TEMP/supergauge"
cd "$RUNNER_TEMP/supergauge"
test "$(git rev-parse HEAD)" = "$SG_COMMIT"
echo "$SG_CHECK_SHA256  conformance/check.py" | sha256sum -c -
sha256sum -c conformance/checker-files.sha256      # every file the checker reads
pip install pyyaml jsonschema cryptography
python conformance/check.py --version
```

`conformance/checker-files.sha256` covers `check.py`, `app_verification.py`,
`independent.py`, `external_gate.py`, `rollout.py`, `checker-version.json`,
`schema/*.json`, `measures/*.md` and
`profiles/floors/*.yaml`. Pinning `check.py` alone is not enough, because the
checker reads the schema, the measure registry and the floors.

## 3. Gate on the pinned checker

```bash
python "$RUNNER_TEMP/supergauge/conformance/check.py" record.aqr.json \
  --level L2 --require-ship --profile auto --json
# T2 and any L4 claim:
python "$RUNNER_TEMP/supergauge/conformance/check.py" record.aqr.json \
  --level L4 --require-ship --require-verified-signature \
  --verify-signature release-keyring.json --profile auto
```

## 4. Drift test for a re-implementation

`conformance/corpus/manifest.json` lists golden cases: a record, checker
arguments, and the expected exit code, level label, signature status,
profile-floor result and key messages. Run them against the pinned checker:

```bash
python "$RUNNER_TEMP/supergauge/conformance/corpus/run_corpus.py"
```

and against your own implementation, which must print the same JSON report as
`check.py --json` (at least `highest_level_label`, `signature.status`,
`profile_floors.failures`, and the exit code):

```bash
python "$RUNNER_TEMP/supergauge/conformance/corpus/run_corpus.py" \
  --command "python -m yourpkg.gauge check {record} {args}"
```

A non-zero exit means drift. Put this in CI next to your unit tests. Do not
point it at a developer checkout path; the clone above is the only input.

## 5. Updating the pin

Bump all three values together, re-run the corpus, and read the CHANGELOG for
behaviour changes (for example, checker 0.4 prints `L4 (signature present, not
verified)` until a key verifies the signature).

## 6. Pins inside this repository

The OFS example trees (`examples/ofs/*/factory/factory.yaml`) pin
`checker-v0.5.0` with commit `ed18c2571fbbed69d27d911420ff29318ffaa847`, the
release commit that set checker 0.5.0, and the sha256 of `conformance/check.py`
there. The tagged commit comes after it and changes only example pins, expected records and
docs, so the checker files are the same at both commits. Check the sha256
rather than requiring the commit to equal the tag commit.
