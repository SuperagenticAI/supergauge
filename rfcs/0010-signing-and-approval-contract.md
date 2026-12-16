---
rfc: 0010
title: Signing and approval contract
status: draft
surface: spec
author: Superagentic AI
created: 2026-12-16
---

# RFC 0010: Signing and approval contract

## Summary

Define exactly which bytes an AQR signature covers, how a verifier finds the
key, how the emitter is told apart from the approver, and how a human release
approval is bound to one record. Canonical bytes follow RFC 8785 (JSON
Canonicalization Scheme, JCS). A DSSE envelope is offered as an equivalent
detached form. Records signed under checker 0.3 keep verifying.

This RFC is a proposal. Core schema and SPEC acceptance follow GOVERNANCE.md;
the reference checker support and fixtures do not imply acceptance.

## Problem

Checker 0.3 signed `json.dumps(sort_keys=True)` bytes. That is Python-specific:
float formatting, non-ASCII escaping and key order for non-BMP keys differ from
other languages, so a Go or TypeScript emitter could not produce verifiable
bytes without reimplementing Python. A2A 1.0 Agent Cards already sign RFC 8785
canonical JSON.

The record also had one identity field, `decision.actor`. Factory emitters
filled it with a service name, while the human who approved the release signed
a separate challenge that never reached the record. A verifier could not tell
who approved, and the signature (when present) did not cover the approval.

Finally, L4 only checked that `decision.signature` was non-empty, so a
placeholder string reached L4. Checker hardening (PR 1 of this series) closes
that; this RFC defines what a real signature is.

## Proposal

### 1. Fields

```yaml
decision:
  verdict: ship
  actor: service:example-factory-gauge      # emitter, kind:id recommended
  approver: human:release-owner@example.com # who authorised the verdict, kind:id
  approval:                                 # optional, covered by the signature
    approved_at: "2026-12-16T18:00:00Z"
    method: hardware-key                    # touch-id, sigstore, ci-oidc, ...
    challenge_digest: sha256:...            # only when an external challenge exists
  rolls_back_to: sha256:...
  signing:                                  # covered by the signature
    scheme: jcs                             # jcs | dsse | sorted-keys (legacy)
    keyid: sha256:<SPKI DER digest>
    signer: human:release-owner@example.com
  signature: ecdsa-p256:<base64 or hex>     # the only field the signature excludes
```

### 2. Canonical bytes

The **unsigned record** is the record with `decision.signature` removed and
nothing else changed. Every other field, including `decision.signing` and
`decision.approval`, is signed, so the scheme, key id and approver cannot be
swapped after signing.

| `decision.signing.scheme` | Signed bytes |
|---|---|
| `jcs` | `JCS(unsigned record)`, UTF-8 |
| `dsse` | `PAE("application/vnd.supergauge.aqr+json", JCS(unsigned record))` (DSSE v1) |
| `sorted-keys` or no `decision.signing` | Legacy checker 0.3 bytes: `json.dumps(unsigned, sort_keys=True, separators=(",", ":"))` |

JCS constraints an emitter must respect: integers stay within plus or minus
2^53 - 1, no NaN or Infinity, object keys are strings. A record that cannot be
canonicalised fails L4 under `jcs` or `dsse`.

### 3. Record digest

`record_digest = "sha256:" + hex(sha256(JCS(unsigned record)))`. The checker
prints it and includes it in `--json` output. It is the stable identity of the
record for receipts, ledgers and release challenges, and it equals the sha256
of the DSSE payload.

### 4. Identities

Identities are `kind:id`, with kind one of `human`, `service`,
`agent`, `ci` or `org`.

- `decision.actor` is the emitter. `kind:id` is recommended; free-form
  strings stay schema-valid for older records.
- `decision.approver` is who authorised the verdict. An `agent:`
  approver blocks release under `--require-ship`: agents, judges and
  monitors may advise, never approve.
- `decision.signing.signer` holds the key. When the approver is `human:`,
  the signer MUST equal the approver, so the signature is the human approval.
- Whether a key belongs to an identity is established by the verifier's keyring
  (section 6), not by the record.

### 5. Binding a human release approval

The normative binding is direct: the human approver signs the record (scheme
`jcs` or `dsse`) with a key the release authority pins. The signature then
covers the verdict, candidate digest, gates, integrity evidence and the approval
metadata in one step.

A release system that also runs a separate challenge (for example a hardware
prompt) MUST include the record digest in the challenge bytes and MAY record the
challenge's digest in `decision.approval.challenge_digest`. A challenge that does
not embed the record digest is not evidence about this record.

Flow for an emitter:

1. Build the record with `decision.signing` set and no `decision.signature`.
2. Get the exact bytes: `python conformance/check.py record.json --signing-payload > payload.bin`
   (or any RFC 8785 implementation).
3. Ask the approver to sign `payload.bin` (ed25519, or ECDSA P-256 with SHA-256).
4. Write `decision.signature: <algorithm>:<base64>`.
5. Verify: `check.py record.json --verify-signature keyring.json --require-ship --require-verified-signature`.

### 6. Keys and key ids

Algorithms: `ed25519` (64-byte signature) and `ecdsa-p256` (DER or 64-byte
r and s, SHA-256). `keyid` is `sha256:` plus the hex sha256 of the public
key's SubjectPublicKeyInfo DER. When present, the verifier only tries keys with
that id.

`--verify-signature` accepts a PEM or base64 key file, a directory of keys, or a
JSON keyring:

```json
{"keys": [{"identity": "human:release-owner@example.com",
           "keyid": "sha256:...",
           "public_key": "-----BEGIN PUBLIC KEY-----
..."}]}
```

With a keyring, a key that verifies but belongs to a different identity than
`decision.signing.signer` fails verification.

### 6a. Signature encoding

Under `jcs` and `dsse` the value after `<algorithm>:` MUST be standard padded
base64. The legacy form (no `decision.signing`) accepted hex or base64 without
saying which, and some base64 text is also valid hex; the checker therefore
tries both decodings for legacy records and keeps only results with the right
length for the algorithm. New emitters should not rely on that.

### 7. DSSE

A record signed with scheme `dsse` converts losslessly to a standard DSSE
envelope and back:

```json
{"payloadType": "application/vnd.supergauge.aqr+json",
 "payload": "<base64 of JCS(unsigned record)>",
 "signatures": [{"keyid": "sha256:...", "sig": "<base64>"}]}
```

The checker accepts the envelope as input. The payload MUST be the JCS bytes of
the record (non-canonical payloads are rejected as malformed) and MUST NOT carry
`decision.signature`. Use the envelope wherever DSSE or in-toto tooling consumes
attestations; use the embedded form where the record travels alone.

### 8. Migration from checker 0.3

- Records without `decision.signing` verify under the legacy bytes, and the
  checker prints a note. Nothing signed before this RFC stops verifying.
- For records that are ASCII-only and use integers and simple decimals, legacy
  and JCS bytes are usually identical, but emitters must not rely on that.
  Differences appear with non-ASCII text (legacy escapes it), floats such as
  1.0 (JCS writes 1), exponents, and non-BMP keys.
- New emitters set `decision.signing.scheme: jcs` (or `dsse`). A later
  major version may drop the legacy scheme.

### 9. Mapping an existing hardware-approval flow

Emitters that already collect a P-256 hardware approval (SuperQode's release
authority is the first) can adopt this RFC without changing the prompt:

| Existing practice | RFC 0010 |
|---|---|
| Release challenge is the canonical bytes of the final record | Keep it. Set `decision.signing.scheme` first and use `signing_payload()` (or `check.py --signing-payload`) as the challenge. Signing `canonical_signing_bytes()` with no `decision.signing` still verifies as legacy |
| `decision.actor: p256:<key_id>` | Still schema-valid (free-form actor). Prefer `actor: service:<emitter>`, put the key id in `decision.signing.keyid` (sha256 of the SPKI DER), and name the person in `decision.approver: human:<id>` and `decision.signing.signer`. T2 floors require a `human:` approver |
| Challenge digest in `decision.reasons` | Allowed as human-readable text, but nothing checks it. When the challenge is the record's signing bytes, the signature over the challenge is `decision.signature` and no separate digest is needed. Otherwise use `decision.approval.challenge_digest` |
| Canonicalisation isolated in one function | Swap that function for RFC 8785 JCS and set `scheme: jcs`. The checker's `jcs()` is stdlib-only and can be copied or called |

## Deterministic or judged

Deterministic. Canonicalisation, digests and signature verification have one
correct answer for the same inputs.

## Evidence required

The public keys (or keyring) the release authority pins. The checker does not
fetch keys or decide which keys are trusted.

## Conformance

- `conformance/fixtures/jcs-vectors.json`: RFC 8785 vectors, including the
  RFC's own number and sorting examples.
- `conformance/fixtures/signing/`: valid and invalid signed records with
  `expected.json`, the public keyring, and `generate.py` to regenerate
  them with fresh throwaway keys. Private keys are never committed.
- `conformance/test_signing.py`.

## Security considerations

- The checker proves that a pinned key signed this exact record. It does not
  prove the key holder looked at the evidence, and it does not authenticate the
  keyring itself.
- An unverified signature is reported as such. Use `--require-verified-signature`
  wherever L4 gates a release.
- Test keys in this repository are for fixtures only.

## Not in scope

Key distribution, revocation, transparency logs and timestamping. Sigstore or a
transparency log can be layered on later by recording a bundle reference in
`decision.approval` through a follow-up RFC.
