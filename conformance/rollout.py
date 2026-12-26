"""Single-project trusted controller for an isolated static preview, never a production deploy."""

import argparse
import fcntl
import json
import os
import secrets
import tempfile
import time
from pathlib import Path

import external_gate
import independent as sg


def save(path, value):
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as f:
        f.write(sg.check.jcs(value))
        f.flush()
        os.fsync(f.fileno())
    os.replace(f.name, path)


def checked_bundle(bundle, trust, revoked, now):
    policy = sg.authenticate("approval/1", bundle["approval"], trust["owner_key"])
    sg.validate_policy(policy, bundle["suite"], now)
    sg.require(
        all(policy[k] == trust[k] for k in ("owner", "project", "target")),
        "wrong_scope",
    )
    revision = sg.digest(policy)
    sg.require(revision not in revoked, "revoked")
    return revision


def execute(home, action, source=None):
    sg.require(
        home.is_dir() and not home.stat().st_mode & 0o077, "private_directory_required"
    )
    with (home / "lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        return locked(home, action, source)


def locked(home, action, source):
    now = int(time.time())
    trust = sg.read(home / "trust.json")
    state_path = home / "state.json"
    state = (
        sg.read(state_path) if state_path.exists() else {"revoked": [], "history": []}
    )
    active = state.get("active")
    if action == "activate":
        bundle = {k: sg.read(source / f"{k}.json") for k in ("approval", "suite")}
        revision = checked_bundle(bundle, trust, state["revoked"], now)
        save(home / (revision[7:] + ".json"), bundle)
        state["active"] = revision
        state.pop("pending", None)
    elif action == "revoke":
        sg.require(active, "no_active_suite")
        state["revoked"].append(active)
        state.pop("active")
        state.pop("pending", None)
    elif action == "export":
        sg.require(state["history"], "no_verified_build")
        current = state["history"][-1]
        data = (home / current["artifact"]).read_bytes()
        sg.require(sg.sha(data) == current["build"], "corrupt_archive")
        sg.require(
            not source.resolve().is_relative_to(home.resolve()), "private_destination"
        )
        with source.open("xb") as dest:
            dest.write(data)
        return current
    elif action == "rollback":
        sg.require(len(state["history"]) > 1, "no_previous_build")
        prior = state["history"][-2]
        data = (home / prior["artifact"]).read_bytes()
        sg.require(sg.sha(data) == prior["build"], "corrupt_archive")
        state["history"].pop()
        state.pop("pending", None)
        save(state_path, state)
        return prior
    else:
        sg.require(active, "no_active_suite")
        bundle = sg.read(home / (active[7:] + ".json"))
        sg.require(
            checked_bundle(bundle, trust, state["revoked"], now) == active,
            "wrong_revision",
        )
        if action == "prepare":
            # Replace the old challenge even if staging the next job fails.
            state.pop("pending", None)
            save(state_path, state)
            request = sg.read(source / "request.json")
            profile = request["profile"]
            sg.require(
                profile in trust["profiles"] and profile in sg.PROFILES,
                "untrusted_profile",
            )
            nonce = secrets.token_hex(24)
            expected = {
                key: trust[key]
                for key in ("owner", "owner_key", "verifier_key", "project", "target")
            }
            for field in ("profile", "candidate_id", "candidate", "build", "producer"):
                expected[field] = request[field]
            if profile == "sg/software-factory":
                expected["blueprint"] = request["blueprint"]
            expected.update(policy=active, nonce=nonce)
            directory = home / nonce
            directory.mkdir(mode=0o700)
            for name, value in (
                bundle
                | {"expected": expected, "producer": sg.read(source / "producer.json")}
            ).items():
                save(directory / f"{name}.json", value)
            html = (source / "index.html").read_bytes()
            sg.require(sg.sha(html) == expected["build"], "wrong_build")
            (directory / "index.html").write_bytes(html)
            sg.preflight(directory, now)
            state["pending"] = {
                "nonce": nonce,
                "context": sg.digest(expected),
                "trust": sg.digest(trust),
            }
        elif action == "promote":
            pending = state.get("pending")
            sg.require(
                pending and pending["trust"] == sg.digest(trust), "no_current_run"
            )
            directory = home / pending["nonce"]
            expected = sg.read(directory / "expected.json")
            sg.require(
                sg.digest(expected) == pending["context"]
                and expected["policy"] == active,
                "stale_context",
            )
            receipt = sg.verify(directory, now)
            data = source.read_bytes()
            projected = external_gate.verify(
                expected,
                sg.read(directory / "acceptance.json"),
                sg.read(directory / "producer.json"),
                data,
                now,
            )
            sg.require(projected == receipt, "receipt_mismatch")
            artifact = pending["nonce"] + ".html"
            with (home / artifact).open("xb") as f:
                f.write(data)
            state["history"].append(
                {
                    "artifact": artifact,
                    "build": expected["build"],
                    "receipt": receipt,
                    "policy": active,
                }
            )
            state.pop("pending")
        else:
            raise sg.Blocked("unknown_action")
    save(state_path, state)
    if action == "prepare":
        return {"run": str(directory)}
    if action == "promote":
        return state["history"][-1]
    return {"active": state.get("active")}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("home", type=Path)
    parser.add_argument(
        "action",
        choices=["activate", "revoke", "prepare", "promote", "rollback", "export"],
    )
    parser.add_argument("source", type=Path, nargs="?")
    args = parser.parse_args()
    try:
        print(json.dumps(execute(args.home, args.action, args.source)))
        return 0
    except Exception as exc:  # noqa: BLE001 - private details must stay on the verifier
        print(
            json.dumps(
                {
                    "result": "hold",
                    "reason": str(exc)
                    if isinstance(exc, sg.Blocked)
                    else "invalid_input",
                }
            )
        )
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
