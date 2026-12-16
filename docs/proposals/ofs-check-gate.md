# Draft proposal: a deterministic `check` gate for the Open Factory Spec

**Status: internal draft. Not submitted.** This file lives only in the
SuperGauge repository for review. Nothing has been posted to the OFS
repository or any other project. It is written so that it could become a
proposal later, aligned with the public OFS issue #2 request for a
command-based gate whose exit code opens it.

## Problem

OFS stages pause on human `gates` and route on prose `when` conditions that
the scope's worker interprets. Scorers are LLM rubrics. A factory therefore
cannot express "do not advance unless this command exits 0 on the exact
candidate", which is the basic building block of CI and of any verification
layer. Teams fall back to instructions in prompts, which an agent can skip,
misread or talk its way past.

## Proposal

Add an optional `checks` map to a blueprint stage, alongside `gates`:

```yaml
stages:
  verify:
    worker: verifier
    prompt: { file: stages/verify.md }
    checks:
      supergauge:
        run: python .supergauge/conformance/check.py "$OFS_ARTIFACT_DIR/record.aqr.json" --require-ship --profile auto
        runner: linux-sandbox          # optional; defaults to the stage worker's runner
        timeoutSeconds: 600
        artifacts: ["record.aqr.json"] # paths the command reads, relative to the artifact dir
    to:
      - stage: release
        when: checks.supergauge passed
      - stage: implement
        when: checks.supergauge failed
```

Semantics (normative wording to refine):

1. After the stage's work completes and before its edges are evaluated, the
   runtime runs each check in order, outside the worker's session, in a fresh
   process the stage worker cannot modify.
2. Exit code 0 is `passed`; any other exit, a timeout, or a failure to start is
   `failed`. There is no third state and no model in the loop.
3. Check results are exposed to edges as `checks.<name>` with the values
   `passed` and `failed`. A runtime MUST NOT follow an edge that requires
   `passed` when the check failed, regardless of the worker's interpretation of
   prose conditions.
4. `gates` still apply after checks. A human can hold a passing candidate; a
   human cannot convert a failed check into a pass without changing the factory
   definition.
5. The runtime records each check's command, exit code, duration and candidate
   reference in the run record.

Schema sketch: `checks` is an object of `^[a-z0-9_-]+$` names to
`{ run: string (required), runner: runnerRef, timeoutSeconds: integer >= 1,
artifacts: string[] }`, with `additionalProperties: false` and the usual
`^x-` pattern.

## Why this is enough for a verification layer

With `checks`, a factory can bind any deterministic verifier (a test suite, a
SuperGauge AQR check, a policy engine) without a vendor extension. SuperGauge's
`x-supergauge` extension and merge-guard hook remain useful for richer
policy (profiles, tiers, signatures), but the core gate would no longer depend
on them.

## Open questions

- Should checks also be allowed on scopes (run when a nested scope ends)?
- Should a failed check be able to end the run (`onFail: fail_run`), like
  `onAsk` for hooks?
- How do checks interact with shared blueprints and `gateOverrides`? A
  matching `checkOverrides` map seems natural.

## Not in this proposal

No SuperGauge-specific fields, no record format, no scoring.
