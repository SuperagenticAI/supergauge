# Independent browser acceptance pilot

The opt-in [checker](../conformance/independent.py) combines an existing producer AQR, a human-signed policy and a separate verifier's signed browser receipt. It supports T1 coding agents and software factories with a self-contained HTML artifact. Standard checker and profile defaults are unchanged.

## Trust boundary

Run the checker and browser verifier from pinned, trusted checkouts on a dedicated worker outside the candidate tree. Use a new private directory per attempt, no worker credentials or network egress, sandboxed Chromium, and an external deadline. Never run candidate setup commands or load modules from the candidate. Only the HTML bytes go to the browser. Keep approvals, suite, screenshots and receipts out of worker-visible logs, caches and Git history. Use synthetic data. A browser can observe the inputs used to exercise it.

The scheduler owns the current policy, keys, target, producer provenance and candidate-to-build mapping. Verify those from trusted CI sources before constructing expected.json. Never take that file or the checker location from a PR. Require a new nonce for each run. On revocation, a rebuild, a target change or a retry, invalidate the old context immediately. Recheck it against the actual promoted build. Store the signing keys separately. Enforce independent author and approver identities through your identity provider. A string comparison alone cannot enforce account separation.

## Approval

The private suite is an ordered, nonempty JSON array. Each case uses data-testid values and a synthetic string. The same assertion must fail in a fresh context and pass after saving and reloading.

```json
[{"id":"notes-1","input":"title","button":"save","output":"saved","value":"Read a book"}]
```

Save as suite.json. Use the checker with Python, cryptography, jsonschema and PyYAML installed. The digest command accepts JSON and returns SHA-256 over RFC 8785 canonical bytes. For HTML use SHA-256 over raw bytes. Digest strings include the sha256: prefix.

```sh
python conformance/independent.py --digest "$PRIVATE/suite.json"
```

An owner reviews policy.json with the fields below. Replace the two digest placeholders and choose an expiry in Unix seconds. The baseline is the approved reference artifact. The checker authenticates that reference by its signed digest. It does not infer correct behavior from it.

```json
{
  "project":"notes", "target":"preview", "author":"human:writer", "owner":"human:reviewer",
  "suite":"<suite digest>", "baseline":"<reference digest>", "expires":1893456000,
  "layers":["browser"],
  "omitted":{"api":"Static page","contract":"No service","mobile":"Web only",
    "security":"Separate review","performance":"Separate review","accessibility":"Separate review"}
}
```

Sign with the reviewer's Ed25519 PEM key on the owner's machine. Publish the resulting approval and matching suite to the private runner only after a successful command. Keep the last approved version active while changes are drafts. A revoked approval must never be selected.

```sh
python conformance/independent.py "$PRIVATE" --approve "$OWNER_PEM" > "$PRIVATE/approval.json"
python conformance/independent.py --digest "$PRIVATE/policy.json"
```

## Trusted run inputs

Prepare a fresh directory with suite.json, approval.json, index.html, producer.json and expected.json. The last file contains these fields.

| Fields | Source |
|---|---|
| project, target, owner, policy | Independently authorized scope, reviewer and active policy digest |
| owner_key, verifier_key | Distinct pinned raw Ed25519 public keys in hex |
| profile, candidate_id, candidate | Expected sg/coding-agent or sg/software-factory, candidate ID and digest |
| blueprint | Required factory blueprint digest for factory runs |
| producer, build, nonce | Canonical producer AQR digest, raw HTML digest and unique scheduler challenge |

The producer must independently meet its profile, have passing native preservation and isolation evidence, and carry external custody, sealed cases and failing controls. Keep unverified local runs on hold. The protected job never upgrades a development record. The signed receipt authenticates the exact producer digest via the context. Trust in the producer before signing depends on the scheduler, not on a self-declared verdict.

After SuperQode runs, independently recheck all inputs, the inventory, screenshot hashes, signed receipt and embedded application AQR from the same directory.

```sh
python conformance/independent.py "$PRIVATE"
```

Exit 0 means this additional check passed. Exit 1 means hold. Treat absence, timeout and every other nonzero exit as a hold too. Receipts expire after 15 minutes or at policy expiry, whichever comes first. Require the normal human release decision where applicable. The pilot supports local revisions and a narrow notes generator. T2 authorization and production rollout remain outside this pilot.

## Local rollout controller

The optional [controller](../conformance/rollout.py) runs on a trusted POSIX host. Give each project and target its own mode 0700 directory. The controller, reviewer and verifier are separate operational roles. The controller must own state and keys must stay outside the run directory. Never expose the controller directory as a web root. Back up state and do not allow a worker to restore an old copy.

Create trust.json with project, target, owner, owner_key, verifier_key and profiles (an array of allowed producer profile IDs). The application directory JOB contains index.html and producer.json. The trusted scheduler must supply request.json with profile, candidate_id, candidate, build, producer and the Factory blueprint digest under blueprint when applicable. Construct these independently of worker claims. Use the digest rules above.

```sh
python conformance/rollout.py "$HOME_PRIVATE" activate "$APPROVED_BUNDLE"
python conformance/rollout.py "$HOME_PRIVATE" prepare "$JOB"
```

Activation authenticates approval.json against suite.json and the pinned reviewer. Drafts have no effect. Prepare issues a fresh nonce and returns a private run directory. Each new preparation supersedes the prior attempt. Pass that directory to SuperQode's sq-accept command under the corresponding profile. Only the latest pending attempt can advance.

```sh
python conformance/rollout.py "$HOME_PRIVATE" promote "$JOB/index.html"
python conformance/rollout.py "$HOME_PRIVATE" export "$NEW_PREVIEW_FILE"
```

Promotion verifies the signed receipt, current policy, certificate and exact submitted bytes, consumes the nonce and updates the local preview history. Export writes only those HTML bytes to a new file. Serve that file in an isolated preview origin. Use rollback to select the previous verified artifact, then export to a new file. Revocation with revoke retires the active policy permanently in this store and cancels pending work. It does not take down an already exported preview. Rollback is an operator action for previously accepted snapshots, independent of new release approval.

## Portable gate for external producers

A trusted CI or OFS job can verify the public certificate without private cases or an installed SuperQode client.

```sh
python conformance/external_gate.py "$TRUSTED_EXPECTED" acceptance.json producer.json index.html
```

Pin the entire checker revision. Obtain expected.json through a separate scheduler channel. Refresh it before each decision and invalidate cached contexts on revocation. The offline check cannot discover revocations by itself. Require exit 0 for the exact deployed bytes plus any normal release approvals. Keep imported reports advisory until they meet the chosen producer profile. A compatible client must pass the same saved/lost browser trial, reject a different artifact, nonce, target, issuer and expired certificate, and fail closed on absent evidence. The local controller has no remote deployment authority.
