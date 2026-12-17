#!/usr/bin/env python3
"""Validate NDJSON fixtures and doc examples against the bmap event schema.

Every file in tests/fixtures/ must be valid, except invalid*.ndjson, where
every line must be rejected. This keeps the schema and the examples in sync
until the Blood implementation can produce real output. Every line in
README.md and docs/*.md that starts with {"v": is checked too, so the docs
cannot drift from the schema.
"""
import json
import pathlib
import re
import sys

from jsonschema import Draft202012Validator, FormatChecker

ROOT = pathlib.Path(__file__).resolve().parent.parent
SCHEMA = json.loads((ROOT / "schema/v1/event.schema.json").read_text())
Draft202012Validator.check_schema(SCHEMA)
validator = Draft202012Validator(SCHEMA, format_checker=FormatChecker())
TYPES = set(SCHEMA["properties"]["type"]["enum"])


def errors_for(event):
    """Validate against the whole schema, then against the event's own
    definition so the reported error points at the field that is wrong."""
    errors = list(validator.iter_errors(event))
    if errors and isinstance(event, dict) and event.get("type") in TYPES:
        typed = {"$defs": SCHEMA["$defs"], "$ref": f"#/$defs/{event['type']}"}
        specific = list(Draft202012Validator(typed, format_checker=FormatChecker()).iter_errors(event))
        if specific:
            return specific
    return errors


failures = 0
for path in sorted((ROOT / "tests/fixtures").glob("*.ndjson")):
    expect_valid = not path.name.startswith("invalid")
    before = failures
    for lineno, line in enumerate(path.read_text().splitlines(), 1):
        if not line.strip():
            continue
        errors = errors_for(json.loads(line))
        if expect_valid and errors:
            failures += 1
            e = errors[0]
            where = "/".join(str(p) for p in e.absolute_path) or "(root)"
            print(f"FAIL {path.name}:{lineno}: {where}: {e.message}")
        elif not expect_valid and not errors:
            failures += 1
            print(f"FAIL {path.name}:{lineno}: expected to be rejected, but it is valid")
    if failures == before:
        print(f"ok   {path.name}")

for path in [ROOT / "README.md", *sorted((ROOT / "docs").glob("*.md"))]:
    before = failures
    for lineno, line in enumerate(path.read_text().splitlines(), 1):
        if not line.startswith('{"v":'):
            continue
        errors = errors_for(json.loads(line))
        if errors:
            failures += 1
            e = errors[0]
            where = "/".join(str(p) for p in e.absolute_path) or "(root)"
            print(f"FAIL {path.relative_to(ROOT)}:{lineno}: {where}: {e.message}")
    if failures == before:
        print(f"ok   {path.relative_to(ROOT)}")

# Built-in payload library: schema, unique names, valid hex, known
# placeholders, and size limit after expanding the placeholders.
PAYLOADS_SCHEMA = json.loads((ROOT / "schema/v1/payloads.schema.json").read_text())
library = json.loads((ROOT / "data/payloads.json").read_text())
before = failures
for e in Draft202012Validator(PAYLOADS_SCHEMA).iter_errors(library):
    failures += 1
    print(f"FAIL data/payloads.json: {'/'.join(map(str, e.absolute_path))}: {e.message}")
names = [p.get("name") for p in library.get("payloads", [])]
for dup in sorted({n for n in names if names.count(n) > 1}):
    failures += 1
    print(f"FAIL data/payloads.json: duplicate name {dup}")
SAMPLE = {"host": "203.0.113.200", "port": "65535", "lhost": "203.0.113.201", "lport": "65535"}
PLACEHOLDER = re.compile(r"\{([a-z_]+)(?::(\d+))?\}")
for p in library.get("payloads", []):
    if p["encoding"] == "hex":
        try:
            size = len(bytes.fromhex(p["data"]))
        except ValueError:
            failures += 1
            print(f"FAIL data/payloads.json: {p['name']}: invalid hex")
            continue
        if p["data"] != p["data"].lower():
            failures += 1
            print(f"FAIL data/payloads.json: {p['name']}: hex must be lowercase")
    else:
        def expand(m):
            key, arg = m.group(1), m.group(2)
            if key == "rand_hex" and arg:
                return "f" * int(arg)
            if key in SAMPLE and not arg:
                return SAMPLE[key]
            raise KeyError(m.group(0))
        try:
            size = len(PLACEHOLDER.sub(expand, p["data"]).encode())
        except KeyError as unknown:
            failures += 1
            print(f"FAIL data/payloads.json: {p['name']}: unknown placeholder {unknown}")
            continue
    if size > 1400:
        failures += 1
        print(f"FAIL data/payloads.json: {p['name']}: {size} bytes, limit is 1400")
if failures == before:
    print(f"ok   data/payloads.json ({len(names)} payloads)")

sys.exit(1 if failures else 0)
