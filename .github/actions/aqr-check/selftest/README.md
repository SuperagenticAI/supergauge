# aqr-check self-test workflow

`aqr-action-selftest.yml` is the self-test workflow for this action. It lives
here, not in `.github/workflows/`, only because the token that opened the PR
had no `workflow` scope and GitHub refuses workflow files from it. To enable it:

```bash
git mv .github/actions/aqr-check/selftest/aqr-action-selftest.yml .github/workflows/
```

Until it is moved it does not run. `conformance/test_adoption.py` runs the same
pass, tampered and malformed cases locally through `run_check.py`.
