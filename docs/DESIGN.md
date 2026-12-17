# pang — Design

Goal: the reference port and service scanner for AI agents. Every decision is checked against one question: *can an agent use it correctly on the first try, with as few tokens as possible?*

## 1. Principles

1. **Machine-readable output first.** NDJSON on stdout by default. Human output (`--human`) is optional.
2. **Versioned contract.** Every event carries `"v"`. Breaking changes bump the version, and `pang schema` returns the JSON Schema.
3. **Self-describing.** `pang describe` returns commands, flags, defaults, and examples as JSON. An agent never needs the man page.
4. **Typed errors.** `{"type":"error","code":"E_SCOPE","message":"...","hint":"..."}` plus stable exit codes.
5. **Streaming.** Each result is emitted as soon as it is known, so an agent can stop early.
6. **Deterministic and non-interactive.** No prompts and no TTY output. With `--seed`, results come out in a reproducible order.
7. **Safe by default.** Explicit scope, rate limiting, and protection against scanning out of scope.
8. **Least privilege.** Connect scan (no root needed, works in Termux). Blood's effects (`needs { Net, Clock, Tasks }`) guarantee the binary does not touch `Fs` unless asked to.

## 2. Commands

| Command | What it does |
|---|---|
| `pang scan <targets>` | Port scan plus service detection |
| `pang probe <host:port>` | Detailed fingerprint of a single port |
| `pang describe` | The CLI contract as JSON |
| `pang schema [event]` | JSON Schema for the events |
| `pang mcp` | MCP server over stdio (tools: `scan`, `probe`, `describe`) |
| `pang version` | `{"version":"…","schema":1,"platform":"…"}` |

### Main `scan` flags

- Targets: IP, CIDR, hostname, or ranges (`10.0.0.1-20`). `-` reads from stdin.
- `--ports` / `-p`: `22,80,443`, `1-1024`, `top100` (default), `top1000`, `all`.
- `--timeout <ms>` (default 1500), `--concurrency <n>` (default 256), `--rate <pps>`.
- `--detect none|banner|full` (default `banner`).
- `--fields host,port,service.name`: projects fields to save tokens.
- `--only open`: emit only open ports (default `open`; use `all` to include closed and filtered).
- `--budget <s>`: hard time limit. When it runs out, emit a `summary` with `"partial":true`.
- `--human`: human-readable table.

## 3. Events (schema v1)

| `type` | Fields |
|---|---|
| `start` | `targets`, `ports`, `ts`, `args` |
| `host` | `host`, `ip`, `state` (`up`/`down`/`unknown`) |
| `port` | `host`, `port`, `proto`, `state` (`open`/`closed`/`filtered`), `service?`, `rtt_ms` |
| `error` | `code`, `message`, `hint?`, `host?`, `port?` |
| `summary` | `open`, `closed`, `filtered`, `hosts_up`, `duration_ms`, `partial`, `exit` |

`service`: `name`, `product?`, `version?`, `tls?{version,cn,san,alpn}`, `banner?` (truncated to 256 bytes, escaped), `confidence` (0–1), `method` (`banner`/`probe`/`port-guess`).

## 4. Exit codes

| Code | Meaning |
|---|---|
| 0 | Completed (with or without open ports) |
| 1 | Completed with partial errors (some hosts unreachable) |
| 2 | Invalid usage (flags or targets) |
| 3 | Out of scope or refused for safety |
| 4 | Budget exhausted (partial results) |
| 5 | Internal error |

## 5. Service detection

1. **Passive banner**: read up to N bytes after connecting (SSH, FTP, SMTP, POP3, IMAP, MySQL, Redis…).
2. **Active probes**: small built-in table of probes (HTTP `HEAD /`, TLS ClientHello, Redis `PING`, Memcached `version`, …), tried in order of likelihood for the port.
3. **TLS**: version, CN/SAN, and ALPN. Inside TLS, apply HTTP detection again.
4. **Fallback**: guess from the well-known port, with low `confidence` and `method:"port-guess"`.

Signatures live in a data file embedded at compile time, readable and easy to extend.

## 6. Architecture (Blood)

```
src/
  main.blood        CLI, argument parsing, exit codes
  targets.blood     Target expansion (CIDR, ranges, DNS)        needs { Net }
  scanner.blood     Concurrent connect scan with timeouts       needs { Net, Clock, Tasks }
  detect/           Banners, probes, TLS, signatures            needs { Net, Clock }
  output.blood      NDJSON / human / field projection
  mcp.blood         MCP server over stdio
  schema.blood      JSON Schema and describe
```

Blood's effect system makes the capabilities auditable: `output.blood` cannot open sockets, and no module touches the filesystem.

## 7. Safety

- Refuses public ranges larger than `/24` without `--i-have-authorization`.
- `--scope <file|cidr>`: an allowlist; anything outside it is rejected with `E_SCOPE`.
- Default rate limit that is conservative, so it does not saturate networks.
- In MCP mode, the scope must be set when the server starts. The model cannot widen it.

## 8. CI / Releases

GitHub Actions workflows, to be added when the compiler is published:

- **`ci.yml`** (every PR and push to `main`): build matrix plus tests. Binaries are uploaded as artifacts so the change can be tested.
- **`release.yml`** (tags `v*` and published releases): builds, `SHA256SUMS`, and binaries attached to the release.

| Target | Runner |
|---|---|
| linux-x86_64 | `ubuntu-latest` |
| linux-arm64 | `ubuntu-24.04-arm` |
| macos-arm64 | `macos-latest` |
| macos-x86_64 | `macos-13` |
| windows-x86_64 | `windows-latest` |
| android-arm64 (Termux) | Cross-compile or native build in Termux (depends on the compiler) |

## 9. Roadmap

- **v0.1**: TCP connect scan, NDJSON, banners, `describe`/`schema`, CI on every platform.
- **v0.2**: Active probes, TLS, `--fields`, `--budget`.
- **v0.3**: MCP server.
- **v0.4**: UDP for common services (DNS, SNMP, NTP), plus IPv6.

## 10. Open questions (depend on the compiler)

- Socket API and timeouts in Blood's stdlib.
- Concurrency model (`Tasks`: work stealing? async?).
- Cross-compilation targets (Android/Termux, Intel macOS, musl).
- TLS: is there a pure-Blood implementation, or do we parse only the ServerHello and certificate?
