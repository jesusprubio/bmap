#!/usr/bin/env python3
"""Runs every literal case in tests/cases/ against a bmap binary.

    python3 scripts/run_cases.py ./bmap            run what this machine can
    python3 scripts/run_cases.py --integration ./bmap  run tests/integration/ instead
    python3 scripts/run_cases.py --merge *.ndjson  join reports of several machines

Prints one JSON result per case: passed, failed, skipped (this machine does
not meet `requires`) or pending (the case is for a later version). Fails if a
case fails. With --merge, it also fails if a case ran on no machine at all.
--integration needs the real services of compose.yaml (`make up`). It also fails
if a case is skipped, because no other machine runs it.
BMAP_LAB=1, set by scripts/lab.sh, says that the test lab is up.
"""
import collections
import json
import os
import pathlib
import platform
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time

from jsonschema import Draft202012Validator, FormatChecker

ROOT = pathlib.Path(__file__).resolve().parent.parent
EVENT = Draft202012Validator(json.loads((ROOT / "schema/v1/event.schema.json").read_text()), format_checker=FormatChecker())
IGNORE = ["ts", "duration_ms", "rtt_ms"]


def conditions():
    root = hasattr(os, "geteuid") and os.geteuid() == 0
    have = {"no-network", "privileged" if root else "unprivileged"}
    if "TERMUX_VERSION" in os.environ:
        have.add("termux")
    have.add({"Linux": "linux", "Darwin": "macos", "Windows": "windows"}.get(platform.system(), "unknown"))
    if os.environ.get("BMAP_LAB") == "1":
        have.add("lab")
    return have


def version_key(text):
    return tuple(int(n) for n in text.split("."))


def family(spec):
    return socket.AF_INET6 if ":" in spec.get("host", "") else socket.AF_INET


class Listener:
    """A TCP service that says `banner` and then waits for the client to leave."""

    def __init__(self, spec):
        self.banner = spec.get("banner", "").encode()
        self.sock = socket.socket(family(spec))
        self.sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.sock.bind((spec.get("host", "127.0.0.1"), spec["port"]))
        self.sock.listen(64)
        threading.Thread(target=self.serve, daemon=True).start()

    def serve(self):
        while True:
            try:
                conn, _ = self.sock.accept()
            except OSError:
                return
            threading.Thread(target=self.talk, args=(conn,), daemon=True).start()

    def talk(self, conn):
        try:
            with conn:
                conn.settimeout(10)
                if self.banner:
                    conn.sendall(self.banner)
                conn.recv(1)
        except OSError:
            pass

    def problems(self):
        return []

    def close(self):
        self.sock.close()


class UdpListener:
    """A UDP service. It answers `reply`, if there is one, to the datagrams that it expects."""

    def __init__(self, spec):
        self.spec, self.left_to_ignore, self.received = spec, spec.get("ignore_first", 0), 0
        self.sock = socket.socket(family(spec), socket.SOCK_DGRAM)
        self.sock.bind((spec.get("host", "127.0.0.1"), spec["port"]))
        threading.Thread(target=self.serve, daemon=True).start()

    def expected(self, data):
        if "only_hex" in self.spec and data != bytes.fromhex(self.spec["only_hex"]):
            return False
        return data.startswith(self.spec.get("only_prefix", "").encode())

    def serve(self):
        while True:
            try:
                data, peer = self.sock.recvfrom(65535)
                self.received += 1
                if not self.expected(data) or "reply" not in self.spec:
                    continue
                if self.left_to_ignore:
                    self.left_to_ignore -= 1
                    continue
                self.sock.sendto(self.spec["reply"].encode(), peer)
            except OSError:
                return

    def problems(self):
        """Compares how many datagrams came with `receives`, leaving time for one too many."""
        if "receives" not in self.spec:
            return []
        time.sleep(0.2)
        want, port = self.spec["receives"], self.spec["port"]
        return [] if self.received == want else [f"UDP port {port} got {self.received} datagrams, expected {want}"]

    def close(self):
        self.sock.close()


def masked(event, ignore):
    """`event` as text, without the values of the fields in `ignore`. `a.b` is the member b of a."""
    event = dict(event)
    for name in ignore:
        outer, dot, inner = name.partition(".")
        if dot and isinstance(event.get(outer), dict) and inner in event[outer]:
            event[outer] = event[outer] | {inner: "*"}
        elif not dot and outer in event:
            event[outer] = "*"
    return json.dumps(event, sort_keys=True)


def judge(case, code, stdout):
    """What is wrong with a run, as a list of sentences."""
    expect, problems = case["expect"], []
    if code != expect["exit"]:
        problems.append(f"exit code {code}, expected {expect['exit']}")
    if "text" in expect:
        def text(printed):
            for name in expect.get("ignore", []):
                printed = re.sub(rf"\b{re.escape(name)}=\S+", f"{name}=*", printed)
            return printed
        if text(stdout) != text(expect["text"]):
            problems.append(f"printed {stdout!r}, expected {expect['text']!r}")
        return problems
    if "json_file" in expect or "json" in expect:
        got = json.loads(stdout)
        if "json" in expect:
            want, ignore = expect["json"], expect.get("ignore", [])
            if masked(got, ignore) != masked(want, ignore):
                problems.append(f"printed {got}, expected {want}")
        else:
            want = json.loads((ROOT / expect["json_file"]).read_text())
            problems += [f"member {k!r} differs from {expect['json_file']}" for k in want if got.get(k) != want[k]]
        if "schema_file" in expect:
            schema = Draft202012Validator(json.loads((ROOT / expect["schema_file"]).read_text()))
            problems += [f"not valid against {expect['schema_file']}: {e.message}" for e in schema.iter_errors(got)]
        return problems
    events = []
    for line in stdout.splitlines():
        try:
            event = json.loads(line)
        except ValueError:
            problems.append(f"not JSON: {line!r}")
            continue
        events.append(event)
        if not case_projects(case):
            problems += [f"invalid event {line}: {e.message}" for e in EVENT.iter_errors(event)][:1]
    ignore = expect.get("ignore", IGNORE)
    got, want = [masked(e, ignore) for e in events], [masked(e, ignore) for e in expect["events"]]
    if expect.get("only_listed", True):
        same = got == want if expect.get("ordered") else collections.Counter(got) == collections.Counter(want)
        if same:
            return problems
    missing = collections.Counter(want) - collections.Counter(got)
    extra = collections.Counter(got) - collections.Counter(want)
    problems += [f"missing event {e}" for e in missing.elements()]
    if expect.get("only_listed", True):
        problems += [f"unexpected event {e}" for e in extra.elements()]
        if not missing and not extra:
            problems.append("events are in another order")
    return problems


def case_projects(case):
    """--fields leaves out fields that the schema requires."""
    return any(a.split("=")[0] == "--fields" for a in case["args"])


def run(binary, case):
    listeners = []
    try:
        for spec in case.get("listen", []):
            listeners.append(UdpListener(spec) if spec.get("proto") == "udp" else Listener(spec))
        env = {k: v for k, v in os.environ.items() if k != "BMAP_SCOPE"} | case.get("env", {})
        started = time.monotonic()
        who = {"user": case["run_as"], "group": case["run_as"], "extra_groups": []} if "run_as" in case else {}
        with subprocess.Popen([binary, *case["args"]], **who, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env) as process:
            timer = threading.Timer(case.get("sigterm_after_ms", 0) / 1000, process.terminate)
            if "sigterm_after_ms" in case:
                timer.start()
            try:
                stdout, stderr = process.communicate(case.get("stdin", "").encode(), timeout=60)
            except subprocess.TimeoutExpired:
                process.kill()
                raise
            finally:
                timer.cancel()
        took = (time.monotonic() - started) * 1000
        problems = judge(case, process.returncode, stdout.decode())
        if took > case["expect"].get("within_ms", 60000):
            problems.append(f"took {took:.0f} ms, expected at most {case['expect']['within_ms']}")
        if stderr:
            problems.append(f"wrote to stderr: {stderr.decode(errors='replace')[:300]!r}")
        for one in listeners:
            problems += one.problems()
        return problems
    except (OSError, ValueError, subprocess.TimeoutExpired) as e:
        return [f"{type(e).__name__}: {e}"]
    finally:
        for one in listeners:
            one.close()


def main(binary, cases="tests/cases", may_skip=True):
    with tempfile.TemporaryDirectory() as folder:
        # A copy that every user can run, for the cases with `run_as`.
        os.chmod(folder, 0o755)
        return run_all(shutil.copy(binary, pathlib.Path(folder) / "bmap"), cases, may_skip)


def run_all(binary, cases, may_skip):
    binary = str(binary)
    version = json.loads(subprocess.run([binary, "version"], capture_output=True, check=True).stdout)["version"]
    have, failed, count = conditions(), 0, collections.Counter()
    for path in sorted((ROOT / cases).glob("*.json")):
        case = json.loads(path.read_text())
        result = {"case": case["name"]}
        lacking = sorted(set(case.get("requires", [])) - have)
        if version_key(case.get("since", "0.0.0")) > version_key(version):
            result |= {"result": "pending", "since": case["since"]}
        elif lacking:
            result |= {"result": "skipped", "lacking": lacking}
        else:
            problems = run(binary, case)
            result |= {"result": "failed", "problems": problems} if problems else {"result": "passed"}
        count[result["result"]] += 1
        print(json.dumps(result), flush=True)
    print(" ".join(f"{k}={v}" for k, v in sorted(count.items())), file=sys.stderr)
    return 1 if count["failed"] or not count["passed"] or (count["skipped"] and not may_skip) else 0


def merge(paths):
    seen = collections.defaultdict(set)
    for path in paths:
        for line in pathlib.Path(path).read_text().splitlines():
            one = json.loads(line)
            seen[one["case"]].add(one["result"])
    bad = 0
    for name in sorted(p.stem for p in (ROOT / "tests/cases").glob("*.json")):
        if "failed" in seen[name] or not seen[name] & {"passed", "pending"}:
            bad += 1
            print(f"FAIL {name}: {', '.join(sorted(seen[name])) or 'no result'} on every machine")
    print(f"{len(seen)} cases, {bad} not verified")
    return 1 if bad else 0


if __name__ == "__main__":
    if len(sys.argv) > 2 and sys.argv[1] == "--merge":
        sys.exit(merge(sys.argv[2:]))
    if len(sys.argv) == 3 and sys.argv[1] == "--integration":
        sys.exit(main(sys.argv[2], "tests/integration", may_skip=False))
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    sys.exit(main(sys.argv[1]))
