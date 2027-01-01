#!/usr/bin/env python3
"""The fail-closed gate for bmap's contract.

CI runs this on every pull request. A change is accepted only if every
check passes; anything the script does not recognise is a failure, not a
warning. It checks:

1. Every JSON Schema in schema/v1/ is itself a valid schema.
2. tests/fixtures/*.ndjson: every line is a valid event, except in
   invalid*.ndjson, where every line must be rejected.
3. tests/cases/*.json and tests/integration/*.json: every case is valid, its name matches its file, its
   expected events are complete valid events, and it ends with exactly one
   summary whose exit code matches the expected one.
4. Coverage: every error code and exit code in the schema is pinned down by
   at least one case of tests/cases/ (except the ones listed in UNTESTABLE).
5. README.md and docs/*.md: every line that starts with {"v": is a valid
   event (or a valid case), so the docs cannot drift from the schemas. The status in
   README.md names the version of package.blood.
6. data/payloads.json: schema, unique names, one payload per UDP port, valid hex, known placeholders,
   and the 1400-byte limit after expanding placeholders.
7. No unknown files under tests/.
8. src/generated.blood is up to date, what `bmap describe` prints is valid against its schema
   (every flag has a description), and data/describe.json lists exactly
   the flags, commands, exit codes and error codes that the code and the
   schema have. Every flag is used by at least one case. The only C functions are
   the three in src/system.blood, the only file that uses std.os.Libc.

scripts/run_cases.py runs the cases against a real binary.
"""
import json
import pathlib
import re
import subprocess
import sys

from jsonschema import Draft202012Validator, FormatChecker

import embed

ROOT = pathlib.Path(__file__).resolve().parent.parent
SCHEMAS = ROOT / "schema/v1"

# Codes that cannot be triggered on purpose. Keep this list short and
# justify every entry.
UNTESTABLE = {
    "E_INTERNAL": "a bug in bmap; there is no input that should cause it",
    5: "exit code of E_INTERNAL",
}

failures = 0


def fail(where, message):
    global failures
    failures += 1
    print(f"FAIL {where}: {message}")


def ok(where):
    print(f"ok   {where}")


def rel(path):
    return path.relative_to(ROOT)


def load_schema(name):
    schema = json.loads((SCHEMAS / name).read_text())
    Draft202012Validator.check_schema(schema)
    return schema


EVENT = load_schema("event.schema.json")
CASE = load_schema("case.schema.json")
PAYLOADS = load_schema("payloads.schema.json")
DESCRIBE = load_schema("describe.schema.json")
event_validator = Draft202012Validator(EVENT, format_checker=FormatChecker())
TYPES = set(EVENT["properties"]["type"]["enum"])
ERROR_CODES = set(EVENT["$defs"]["error"]["properties"]["code"]["enum"])
EXIT_CODES = set(EVENT["$defs"]["summary"]["properties"]["exit"]["enum"])


def event_errors(event):
    """Validate against the whole schema, then against the event's own
    definition so the reported error points at the field that is wrong."""
    errors = list(event_validator.iter_errors(event))
    if errors and isinstance(event, dict) and event.get("type") in TYPES:
        typed = {"$defs": EVENT["$defs"], "$ref": f"#/$defs/{event['type']}"}
        specific = list(Draft202012Validator(typed, format_checker=FormatChecker()).iter_errors(event))
        if specific:
            return specific
    return errors


def describe(error):
    where = "/".join(str(p) for p in error.absolute_path) or "(root)"
    return f"{where}: {error.message}"


# 2. Fixtures -------------------------------------------------------------
for path in sorted((ROOT / "tests/fixtures").glob("*.ndjson")):
    expect_valid = not path.name.startswith("invalid")
    before = failures
    for lineno, line in enumerate(path.read_text().splitlines(), 1):
        if not line.strip():
            continue
        errors = event_errors(json.loads(line))
        if expect_valid and errors:
            fail(f"{rel(path)}:{lineno}", describe(errors[0]))
        elif not expect_valid and not errors:
            fail(f"{rel(path)}:{lineno}", "expected to be rejected, but it is valid")
    if failures == before:
        ok(rel(path))

# 3. Cases ----------------------------------------------------------------
case_validator = Draft202012Validator(CASE)
covered_errors, covered_exits, used_args = set(), set(), set()
for path in [p for folder in ("cases", "integration") for p in sorted((ROOT / "tests" / folder).glob("*.json"))]:
    before = failures
    case = json.loads(path.read_text())
    errors = list(case_validator.iter_errors(case))
    for e in errors:
        fail(rel(path), describe(e))
    if errors:
        continue
    if case["name"] != path.stem:
        fail(rel(path), f"name {case['name']!r} does not match the file name")
    expect = case["expect"]
    # Integration cases run on one platform only, so they do not count as coverage.
    counts = path.parent.name == "cases"
    if counts:
        used_args |= {a.split("=")[0] for a in case["args"]}
        covered_exits.add(expect["exit"])
    if "json_file" in expect and not (ROOT / expect["json_file"]).is_file():
        fail(rel(path), f"no such file: {expect['json_file']}")
    if "events" not in expect:
        if failures == before:
            ok(rel(path))
        continue
    projected = any(a.split("=")[0] == "--fields" for a in case["args"])
    events = expect["events"]
    for n, event in enumerate(events):
        # --fields leaves out fields that the schema requires.
        for e in [] if projected and event.get("type") in ("host", "port") else event_errors(event)[:1]:
            fail(rel(path), f"events/{n}/{describe(e)}")
        if counts and event.get("type") == "error":
            covered_errors.add(event.get("code"))
    summaries = [e for e in events if e.get("type") == "summary"]
    if len(summaries) != 1 or events[-1].get("type") != "summary":
        fail(rel(path), "must end with exactly one summary event")
    elif summaries[0].get("exit") != expect["exit"]:
        fail(rel(path), f"summary exit {summaries[0].get('exit')} != expect.exit {expect['exit']}")
    if failures == before:
        ok(rel(path))

# 4. Coverage -------------------------------------------------------------
before = failures
for code in sorted(ERROR_CODES - covered_errors - UNTESTABLE.keys()):
    fail("coverage", f"no case pins down error code {code}")
for code in sorted(EXIT_CODES - covered_exits - UNTESTABLE.keys()):
    fail("coverage", f"no case pins down exit code {code}")
if failures == before:
    ok(f"coverage ({len(ERROR_CODES)} error codes, {len(EXIT_CODES)} exit codes)")

# 5. Doc examples ---------------------------------------------------------
for path in [ROOT / "README.md", *sorted((ROOT / "docs").glob("*.md"))]:
    before = failures
    for lineno, line in enumerate(path.read_text().splitlines(), 1):
        if line.startswith('{"v":'):
            obj = json.loads(line)
            if "type" not in obj and "name" in obj:  # a test case example
                errors = list(case_validator.iter_errors(obj))
            else:
                errors = event_errors(obj)
            for e in errors[:1]:
                fail(f"{rel(path)}:{lineno}", describe(e))
    if failures == before:
        ok(rel(path))

before = failures
status = re.findall(r"^> \*\*Status: v(\S+)\.\*\*", (ROOT / "README.md").read_text(), re.M)
if status != [embed.document()["version"]]:
    fail("README.md", f"the status must name version {embed.document()['version']} of package.blood once, found {status}")
if failures == before:
    ok("README.md status")

# 6. Payload library ------------------------------------------------------
before = failures
library = json.loads((ROOT / "data/payloads.json").read_text())
for e in Draft202012Validator(PAYLOADS).iter_errors(library):
    fail("data/payloads.json", describe(e))
names = [p.get("name") for p in library.get("payloads", [])]
for dup in sorted({n for n in names if names.count(n) > 1}):
    fail("data/payloads.json", f"duplicate name {dup}")
SAMPLE = {"host": "203.0.113.200", "port": "65535", "lhost": "203.0.113.201", "lport": "65535"}
PLACEHOLDER = re.compile(r"\{([a-z_]+)(?::(\d+))?\}")


def expand(match):
    key, arg = match.group(1), match.group(2)
    if key == "rand_hex" and arg:
        return "f" * int(arg)
    if key in SAMPLE and not arg:
        return SAMPLE[key]
    raise KeyError(match.group(0))


udp_ports = [port for p in library.get("payloads", []) if p.get("proto") == "udp" for port in p.get("ports", [])]
for dup in sorted({p for p in udp_ports if udp_ports.count(p) > 1}):
    fail("data/payloads.json", f"UDP port {dup} has two default payloads")
for p in library.get("payloads", []):
    where = f"data/payloads.json: {p.get('name')}"
    if p.get("encoding") == "hex":
        try:
            size = len(bytes.fromhex(p["data"]))
        except ValueError:
            fail(where, "invalid hex")
            continue
        if p["data"] != p["data"].lower():
            fail(where, "hex must be lowercase")
    else:
        try:
            size = len(PLACEHOLDER.sub(expand, p.get("data", "")).encode())
        except KeyError as unknown:
            fail(where, f"unknown placeholder {unknown}")
            continue
    if size > 1400:
        fail(where, f"{size} bytes, limit is 1400")
if failures == before:
    ok(f"data/payloads.json ({len(names)} payloads)")

# 7. No unknown files under tests/ ----------------------------------------
before = failures
KNOWN = [("fixtures", ".ndjson"), ("cases", ".json"), ("integration", ".json")]
for path in sorted((ROOT / "tests").rglob("*")):
    if path.is_dir():
        continue
    parts = path.relative_to(ROOT / "tests").parts
    if len(parts) != 2 or (parts[0], path.suffix) not in KNOWN:
        fail(rel(path), "unknown file under tests/ (allowed: fixtures/*.ndjson, cases/*.json, integration/*.json)")
if failures == before:
    ok("tests/ layout")

# 8. The contract and the code say the same --------------------------------
before = failures
if subprocess.run([sys.executable, str(ROOT / "scripts/embed.py"), "--check"]).returncode:
    fail("src/generated.blood", "out of date")
contract = embed.document()
for e in Draft202012Validator(DESCRIBE).iter_errors(contract):
    fail("data/describe.json", describe(e))
cli = (ROOT / "src/cli.blood").read_text()


def listed(function):
    """The string literals in the list that a function of src/cli.blood returns."""
    body = re.search(rf"pub fn {function}\(\) -> Vec<str> \{{(.*?)\n\}}", cli, re.S).group(1)
    return set(re.findall(r'"([^"]+)"', body))


def same(what, documented, actual):
    for name in sorted(documented ^ actual):
        where = "the code or schema" if name in documented else "data/describe.json"
        fail("contract", f"{what} {name} is missing in {where}")


same("flag", {f["name"] for f in contract["flags"]}, listed("flags"))
same("command", {c["name"] for c in contract["commands"]}, listed("commands"))
same("exit code", set(contract["exit_codes"]), {str(c) for c in EXIT_CODES})
same("error code", set(contract["error_codes"]), ERROR_CODES)
for flag in contract["flags"]:
    if not {flag["name"], flag.get("short")} & used_args:
        fail("coverage", f"no case uses {flag['name']}")
# FFI: three C functions, declared in one file.
package = re.sub(r"//.*", "", (ROOT / "package.blood").read_text())
if re.findall(r"\bffi\b.*", package) != ['ffi: Ffi { symbols: ["getsockname", "if_nametoindex", "socket"] }']:
    fail("package.blood", 'the only FFI allowed is: ffi: Ffi { symbols: ["getsockname", "if_nametoindex", "socket"] }')
for path in sorted((ROOT / "src").rglob("*.blood")):
    if path.name != "system.blood" and re.search(r"^\s*[a-z ]*\bextern\b", path.read_text(), re.M):
        fail(rel(path), "C functions are declared only in src/system.blood")
# Libc can open files, so main only provides it, for the layer Echo.Live.
LIBC_PROVIDE = "    provide { std.tasks.PoolTasks, System, std.os.Libc, Echo.Live } {"
for path in sorted((ROOT / "src").rglob("*.blood")):
    if path.name in ("system.blood", "generated.blood"):
        continue
    lines = [line for line in path.read_text().splitlines() if re.search(r"\bLibc\b", line)]
    if lines != ([LIBC_PROVIDE] if path.name == "main.blood" else []):
        fail(rel(path), "std.os.Libc is used only in src/system.blood, and provided once in main")
if failures == before:
    ok(f"contract ({len(contract['flags'])} flags, {len(contract['commands'])} commands)")

print(f"\n{'FAILED' if failures else 'PASSED'}: {failures} failure(s)")
sys.exit(1 if failures else 0)
