#!/usr/bin/env python3
"""SuperGauge quality agent: a thin, stdlib MCP server around the pinned check.py.

Advisory only. Every result carries "authorizationGranted": false. The agent
reports what the checker says; it never signs, approves or ships anything.
See bindings/quality-agent/v1.md.

    python conformance/quality_agent.py                 # MCP over stdio
    python conformance/quality_agent.py --checker PATH --expect-sha256 HEX
    python conformance/quality_agent.py call aqr_check '{"recordJson": "..."}'

Only the Python standard library is imported here. check.py (run as a
subprocess) needs pyyaml and jsonschema, as usual.
"""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
DEFAULT_CHECKER = HERE / "check.py"
SERVER_NAME = "supergauge-quality-agent"
SERVER_VERSION = "1.0.0"
RESULT_SCHEMA_VERSION = "1"
EXTENSION_URI = "https://superqode.dev/extensions/supergauge/quality-agent/v1"
PROTOCOL_VERSIONS = ("2025-06-18", "2025-03-26", "2024-11-05")
MAX_RECORD_BYTES = 2 * 1024 * 1024
LEVELS = ("L1", "L2", "L3", "L4")
TIERS = ("T0", "T1", "T2")
LEVEL_DOCS = {
    "L1": "conformance/README.md (L1: schema valid)",
    "L2": "SPEC.md section 4 and conformance/README.md (L2: gates and decision)",
    "L3": "SPEC.md sections 2.4 and 4 (L3: held-out, pass^k, integrity)",
    "L4": "rfcs/0010-signing-and-approval-contract.md (L4: evidence and signature)",
}

RECORD_INPUT = {
    "recordJson": {"type": "string", "minLength": 2, "description": "The AQR as a JSON string, passed to the checker unchanged."},
}
TOOLS = [
    {
        "name": "aqr_check",
        "title": "Check an Agent Quality Record",
        "description": (
            "Run the pinned SuperGauge checker on a record and return its report. "
            "Advisory: the result never authorises a release (authorizationGranted is always false)."
        ),
        "inputSchema": {
            "type": "object",
            "additionalProperties": False,
            "required": ["recordJson"],
            "properties": {
                **RECORD_INPUT,
                "level": {"enum": list(LEVELS)},
                "requireShip": {"type": "boolean"},
                "profile": {"type": "string", "description": "A profile id such as sg/software-factory, or auto"},
                "tier": {"enum": list(TIERS)},
                "keyring": {"type": "object", "description": "Inline keyring {keys: [{identity, public_key, keyid}]} with public keys only"},
                "requireVerifiedSignature": {"type": "boolean"},
            },
        },
        "annotations": {"readOnlyHint": True, "destructiveHint": False, "idempotentHint": True, "openWorldHint": False},
    },
    {
        "name": "aqr_explain",
        "title": "Explain what blocks a record",
        "description": (
            "List, per level, why a record falls short of a target level, profile floor or release, "
            "with where to read more. Deterministic; no model is called."
        ),
        "inputSchema": {
            "type": "object",
            "additionalProperties": False,
            "required": ["recordJson"],
            "properties": {
                **RECORD_INPUT,
                "targetLevel": {"enum": list(LEVELS)},
                "profile": {"type": "string"},
                "tier": {"enum": list(TIERS)},
            },
        },
        "annotations": {"readOnlyHint": True, "destructiveHint": False, "idempotentHint": True, "openWorldHint": False},
    },
    {
        "name": "aqr_profile_floor",
        "title": "Show a profile tier's floors",
        "description": "Return the published presence and structure requirements for a profile tier (no numeric floors).",
        "inputSchema": {
            "type": "object",
            "additionalProperties": False,
            "required": ["profile", "tier"],
            "properties": {"profile": {"type": "string"}, "tier": {"enum": list(TIERS)}},
        },
        "annotations": {"readOnlyHint": True, "destructiveHint": False, "idempotentHint": True, "openWorldHint": False},
    },
]


class ToolInputError(ValueError):
    pass


class QualityAgent:
    def __init__(self, checker: Path = DEFAULT_CHECKER, expect_sha256: str | None = None):
        self.checker = Path(checker).resolve()
        if not self.checker.is_file():
            raise SystemExit(f"checker not found: {self.checker}")
        self.checker_sha256 = hashlib.sha256(self.checker.read_bytes()).hexdigest()
        if expect_sha256 and expect_sha256.lower() != self.checker_sha256:
            raise SystemExit(
                f"checker sha256 {self.checker_sha256} does not match the pinned {expect_sha256}; refusing to start"
            )

    # -- helpers -----------------------------------------------------------
    def _envelope(self, tool: str, body: dict[str, Any]) -> dict[str, Any]:
        return {
            "schemaVersion": RESULT_SCHEMA_VERSION,
            "tool": tool,
            "advisory": True,
            "authorizationGranted": False,
            "checker": {"path": self.checker.name, "sha256": self.checker_sha256},
            **body,
        }

    @staticmethod
    def _validate(args: Any, tool: dict[str, Any]) -> dict[str, Any]:
        if not isinstance(args, dict):
            raise ToolInputError("arguments must be an object")
        schema = tool["inputSchema"]
        for key in schema["required"]:
            if key not in args:
                raise ToolInputError(f"missing required argument {key}")
        for key, value in args.items():
            spec = schema["properties"].get(key)
            if spec is None:
                raise ToolInputError(f"unknown argument {key}")
            if "enum" in spec and value not in spec["enum"]:
                raise ToolInputError(f"{key} must be one of {', '.join(spec['enum'])}")
            expected = spec.get("type")
            kinds = {"string": str, "boolean": bool, "object": dict}
            if expected and not isinstance(value, kinds[expected]):
                raise ToolInputError(f"{key} must be a {expected}")
        record_json = args.get("recordJson")
        if record_json is not None:
            if len(record_json.encode("utf-8")) > MAX_RECORD_BYTES:
                raise ToolInputError(f"recordJson is larger than {MAX_RECORD_BYTES} bytes")
            try:
                json.loads(record_json)
            except ValueError as exc:
                raise ToolInputError(f"recordJson is not valid JSON: {exc}") from None
        return args

    def _run_checker(self, args: dict[str, Any], extra: list[str] | None = None) -> tuple[int, dict[str, Any]]:
        with tempfile.TemporaryDirectory(prefix="sg-qa-") as tmp:
            record_path = Path(tmp) / "record.json"
            record_path.write_text(args["recordJson"], encoding="utf-8")
            cmd = [sys.executable, str(self.checker), str(record_path), "--json"]
            if args.get("level"):
                cmd += ["--level", args["level"]]
            if args.get("requireShip"):
                cmd.append("--require-ship")
            if args.get("profile"):
                cmd += ["--profile", args["profile"]]
            if args.get("tier"):
                if not args.get("profile"):
                    raise ToolInputError("tier needs profile")
                cmd += ["--tier", args["tier"]]
            if args.get("keyring") is not None:
                ring = Path(tmp) / "keyring.json"
                ring.write_text(json.dumps(args["keyring"]), encoding="utf-8")
                cmd += ["--verify-signature", str(ring)]
            if args.get("requireVerifiedSignature"):
                cmd.append("--require-verified-signature")
            cmd += extra or []
            proc = subprocess.run(cmd, capture_output=True, text=True, timeout=120, check=False)
        try:
            report = json.loads(proc.stdout)
        except ValueError:
            message = (proc.stderr or proc.stdout).strip().splitlines()
            raise ToolInputError(message[-1] if message else f"checker exited {proc.returncode}") from None
        return proc.returncode, report

    # -- tools -------------------------------------------------------------
    def aqr_check(self, args: dict[str, Any]) -> dict[str, Any]:
        code, report = self._run_checker(args)
        return self._envelope("aqr_check", {
            "checkerExitCode": code,
            "meetsRequest": code == 0,
            "recordDigest": report.get("record_digest"),
            "highestLevel": report.get("highest_level"),
            "highestLevelLabel": report.get("highest_level_label"),
            "signatureStatus": (report.get("signature") or {}).get("status"),
            "report": report,
        })

    def aqr_explain(self, args: dict[str, Any]) -> dict[str, Any]:
        code, report = self._run_checker({**args, "requireShip": True})
        reached = report.get("highest_level")
        target = args.get("targetLevel")
        if target is None:
            index = LEVELS.index(reached) + 1 if reached in LEVELS else 0
            target = LEVELS[min(index, len(LEVELS) - 1)]
        blocking = []
        for level in LEVELS[: LEVELS.index(target) + 1]:
            entry = (report.get("levels") or {}).get(level) or {}
            for failure in entry.get("failures") or []:
                blocking.append({"level": level, "failure": failure, "readMore": LEVEL_DOCS[level]})
        sig = report.get("signature") or {}
        notes = []
        if sig.get("status") == "unverified":
            notes.append("Signature is present but unverified; pass a keyring to aqr_check to verify it.")
        elif sig.get("status") in {"malformed", "invalid"}:
            notes.append(f"Signature is {sig.get('status')}: {sig.get('detail') or '; '.join(sig.get('errors') or [])}")
        floors = report.get("profile_floors") or {}
        release = report.get("release") or {}
        return self._envelope("aqr_explain", {
            "checkerExitCode": code,
            "recordDigest": report.get("record_digest"),
            "reached": reached,
            "target": target,
            "targetMet": reached in LEVELS and LEVELS.index(reached) >= LEVELS.index(target),
            "blocking": blocking,
            "profileFailures": floors.get("failures") or [],
            "profileWarnings": floors.get("warnings") or [],
            "releaseBlockers": release.get("blockers") or [],
            "malformed": report.get("malformed") or [],
            "notes": notes,
        })

    def aqr_profile_floor(self, args: dict[str, Any]) -> dict[str, Any]:
        profile = args["profile"]
        if not isinstance(profile, str) or not profile.startswith("sg/") or "/" in profile[3:] or ".." in profile:
            raise ToolInputError(f"unknown profile {profile!r}")
        sys.path.insert(0, str(self.checker.parent))
        try:
            import check  # the pinned checker module; needs pyyaml for floors
            floors = check.load_floors(profile)
            requirements = check.tier_requirements(floors, args["tier"])
        except Exception as exc:  # report, never crash the server
            raise ToolInputError(str(exc)) from None
        finally:
            sys.path.pop(0)
        return self._envelope("aqr_profile_floor", {
            "profile": profile,
            "tier": args["tier"],
            "versions": floors.get("versions", []),
            "numericFloors": floors.get("numeric_floors", "none"),
            "requirements": requirements,
        })

    def call(self, name: str, args: Any) -> dict[str, Any]:
        tool = next((t for t in TOOLS if t["name"] == name), None)
        if tool is None:
            raise ToolInputError(f"unknown tool {name}")
        return getattr(self, name)(self._validate(args, tool))

    # -- MCP over stdio ----------------------------------------------------
    def handle(self, message: dict[str, Any]) -> dict[str, Any] | None:
        method = message.get("method")
        msg_id = message.get("id")
        if msg_id is None:  # notification
            return None
        if method == "initialize":
            asked = (message.get("params") or {}).get("protocolVersion")
            result = {
                "protocolVersion": asked if asked in PROTOCOL_VERSIONS else PROTOCOL_VERSIONS[0],
                "capabilities": {"tools": {"listChanged": False}},
                "serverInfo": {"name": SERVER_NAME, "version": SERVER_VERSION},
                "instructions": "Advisory quality checks for Agent Quality Records. Results never authorise a release.",
            }
        elif method == "ping":
            result = {}
        elif method == "tools/list":
            result = {"tools": TOOLS}
        elif method == "tools/call":
            params = message.get("params") or {}
            try:
                structured = self.call(params.get("name"), params.get("arguments") or {})
                result = {
                    "content": [{"type": "text", "text": json.dumps(structured, indent=2)}],
                    "structuredContent": structured,
                    "isError": False,
                }
            except (ToolInputError, subprocess.TimeoutExpired) as exc:
                result = {"content": [{"type": "text", "text": f"error: {exc}"}], "isError": True}
        else:
            return {"jsonrpc": "2.0", "id": msg_id, "error": {"code": -32601, "message": f"method not found: {method}"}}
        return {"jsonrpc": "2.0", "id": msg_id, "result": result}

    def serve(self, stdin=sys.stdin, stdout=sys.stdout) -> None:
        for line in stdin:
            line = line.strip()
            if not line:
                continue
            try:
                message = json.loads(line)
                if not isinstance(message, dict):
                    raise ValueError("not an object")
            except ValueError:
                reply: dict[str, Any] | None = {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "parse error"}}
            else:
                reply = self.handle(message)
            if reply is not None:
                stdout.write(json.dumps(reply) + "\n")
                stdout.flush()


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    checker = os.environ.get("SUPERGAUGE_CHECK", str(DEFAULT_CHECKER))
    expect = os.environ.get("SUPERGAUGE_CHECK_SHA256")
    while argv and argv[0].startswith("--"):
        flag = argv.pop(0)
        if flag in {"--checker", "--expect-sha256"} and argv:
            value = argv.pop(0)
            checker, expect = (value, expect) if flag == "--checker" else (checker, value)
        else:
            print(f"unknown option {flag}", file=sys.stderr)
            return 3
    agent = QualityAgent(Path(checker), expect)
    if argv and argv[0] == "call":
        if len(argv) != 3:
            print("usage: quality_agent.py call TOOL JSON_ARGUMENTS", file=sys.stderr)
            return 3
        try:
            print(json.dumps(agent.call(argv[1], json.loads(argv[2])), indent=2))
        except (ToolInputError, ValueError) as exc:
            print(f"error: {exc}", file=sys.stderr)
            return 3
        return 0
    agent.serve()
    return 0


if __name__ == "__main__":
    sys.exit(main())
