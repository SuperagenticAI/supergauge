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

The `checker` pin in both trees uses placeholder commit and sha256 values
because `checker-v0.4.0` is not tagged yet; the validator warns about it.
