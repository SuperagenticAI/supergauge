# Open Factory Spec examples

Reference trees and tooling for the SuperGauge OFS adapter. Read
[`docs/emitters/open-factory-spec.md`](../../docs/emitters/open-factory-spec.md)
first. Not tested against any OFS runtime.

| Path | What |
|---|---|
| `0.1/factory/`, `0.2.0/factory/` | Example factory trees with an `x-supergauge` policy, a verify stage and a task-set suite; 0.2.0 adds a merge-guard hook source |
| `<version>/evidence.json` | What a verify stage reports for one run |
| `<version>/expected-aqr.json` | The AQR `ofs_to_aqr.py` must produce |
| `0.2.0/factory/skills/supergauge-verify/SKILL.md` | Skill for the verify-stage worker |
| `hooks/supergauge/` | `hooks.json` (cursor profile) and `merge_guard.py` |
| `x_supergauge.py` | Validator / handler reference logic |
| `ofs_to_aqr.py` | Reference projection |

```bash
python examples/ofs/x_supergauge.py examples/ofs/0.2.0/factory
python examples/ofs/ofs_to_aqr.py examples/ofs/0.2.0/factory examples/ofs/0.2.0/evidence.json > /tmp/record.json
python conformance/check.py /tmp/record.json --require-ship --profile auto
```

The `checker` pin in both trees is real: tag `checker-v0.5.0`, commit
`ed18c2571fbbed69d27d911420ff29318ffaa847` and the sha256 of
`conformance/check.py` at that commit. A factory tree cannot contain the sha of
the commit that contains it, so the pin names the release commit that bumped
the checker to 0.5.0. The tag `checker-v0.5.0` points at a later commit, which
updates the pins, examples and docs; the checker files are byte-identical at both
commits (`conformance/checker-files.sha256` matches). Verify the sha256, and
accept the pinned commit when it is the tag commit or the release commit with identical
checker files.
