# bmap — Design

Goal: the reference port and service scanner for AI agents. Every decision is checked against one question: *can an agent use it correctly on the first try, with as few tokens as possible?*

## 1. Principles

1. **Machine-readable output first.** NDJSON on stdout by default. Human output (`--human`) is optional.
2. **Versioned contract.** Every event carries `"v"`. Breaking changes bump the version, and `bmap schema` returns the JSON Schema.
3. **Self-describing.** `bmap describe` returns commands, flags, defaults, and examples as JSON. An agent never needs the man page.
4. **Typed errors.** `{"type":"error","code":"E_SCOPE","message":"...","hint":"..."}` plus stable exit codes.
5. **Streaming.** Each result is emitted as soon as it is known, so an agent can stop early.
6. **Deterministic and non-interactive.** No prompts and no TTY output. With `--seed`, results come out in a reproducible order.
7. **Safe by default.** Explicit scope, rate limiting, and protection against scanning out of scope.
8. **The CLI is the interface.** No MCP server or other wrapper: any agent with a shell already knows how to run a command and read JSON. A wrapper would add a dependency, a process, and tokens (tool definitions in context) without adding anything.
9. **Least privilege.** Connect scan (no root needed, works in Termux). Blood's effects (`needs { Net, Clock, Tasks }`) guarantee the binary does not touch `Fs` unless asked to.

## 2. Commands

| Command | What it does |
|---|---|
| `bmap scan <targets>` | Port scan plus service detection |
| `bmap probe <host:port>` | Detailed fingerprint of a single port |
| `bmap describe` | The CLI contract as JSON |
| `bmap schema [event]` | JSON Schema for the events |
| `bmap version` | `{"version":"…","schema":1,"platform":"…"}` |

### Main `scan` flags

- Targets: IP, CIDR, hostname, or ranges (`10.0.0.1-20`). `-` reads from stdin.
- `--ports` / `-p`: `22,80,443`, `1-1024`, `top100` (default), `top1000`, `all`.
- `--timeout <ms>` (default 1500), `--concurrency <n>` (default 256), `--rate <pps>`.
- `--detect none|banner|full|agents` (default `banner`).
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

The JSON Schema lives in [`schema/v1/event.schema.json`](../schema/v1/event.schema.json). Example outputs live in `tests/fixtures/`, and CI validates them against the schema on every pull request (`scripts/validate_fixtures.py`). `bmap schema` prints this same file.

## 4. Exit codes

| Code | Meaning |
|---|---|
| 0 | Completed (with or without open ports) |
| 1 | Completed with partial errors (some hosts unreachable) |
| 2 | Invalid usage (flags or targets) |
| 3 | Out of scope or refused for safety |
| 4 | Budget exhausted (partial results) |
| 5 | Internal error |

Error codes (`error.code`):

| Code | Meaning |
|---|---|
| `E_USAGE` | Invalid flags or arguments |
| `E_TARGET` | Invalid target (bad IP, CIDR, or range) |
| `E_RESOLVE` | Hostname could not be resolved |
| `E_SCOPE` | Target out of scope or refused for safety |
| `E_UNREACHABLE` | Host or network unreachable |
| `E_BUDGET` | Time budget exhausted |
| `E_INTERNAL` | Bug in bmap |

## 5. Service detection

1. **Passive banner**: read up to N bytes after connecting (SSH, FTP, SMTP, POP3, IMAP, MySQL, Redis…).
2. **Active probes**: small built-in table of probes (HTTP `HEAD /`, TLS ClientHello, Redis `PING`, Memcached `version`, …), tried in order of likelihood for the port.
3. **TLS**: version, CN/SAN, and ALPN. Inside TLS, apply HTTP detection again.
4. **Fallback**: guess from the well-known port, with low `confidence` and `method:"port-guess"`.

Signatures live in a data file embedded at compile time, readable and easy to extend.

## 6. AI agent and service discovery (`--detect agents`)

bmap identifies AI infrastructure on the network: agents, MCP servers, and model endpoints. Examples include shadow AI, exposed Ollama instances, and MCP servers without authentication.

| Category | Signals (examples) |
|---|---|
| MCP servers (Streamable HTTP / SSE) | `POST /mcp` with `initialize`, `GET /sse`; reports `serverInfo`, tools, and whether it requires auth |
| A2A agents | `/.well-known/agent.json` (Agent Card): name, skills, endpoints |
| OpenAI-compatible APIs | `GET /v1/models` (vLLM, LM Studio :1234, LocalAI, llama.cpp server :8080, LiteLLM :4000) |
| Ollama | `:11434`, `GET /api/tags` returns the loaded models |
| Agent frameworks and UIs | LangServe (`/docs`, `/invoke`), Open WebUI, Gradio, Streamlit, ComfyUI :8188, Jupyter :8888 |
| Vector databases | Qdrant :6333, Chroma :8000, Weaviate :8080, Milvus :19530 |

Added fields in the `port` event:

```json
{"v":1,"type":"port","host":"10.0.0.7","port":11434,"state":"open",
 "service":{"name":"ollama","version":"0.5.1","confidence":0.99},
 "ai":{"kind":"model-server","auth":false,"models":["llama3.1:8b"],"risk":"unauthenticated"}}
```

- `ai.kind`: `mcp-server`, `a2a-agent`, `model-server`, `agent-ui`, `vector-db`.
- `ai.auth`: whether it requires authentication (checked without credentials, and nothing is ever invoked).
- `ai.models` / `ai.tools`: loaded models, or tool names an MCP server exposes (listed, never called).
- `ai.risk`: a short label (`unauthenticated`, `exposed-tools`, `public-bind`), so an agent can prioritise.
- Probes are **read-only**: they list, they never call tools or generate tokens.
- `bmap scan 10.0.0.0/24 --detect agents` scans only the relevant ports (preset `ai`), which makes it fast.

## 7. Architecture (Blood)

```
src/
  main.blood        CLI, argument parsing, exit codes
  targets.blood     Target expansion (CIDR, ranges, DNS)        needs { Net }
  scanner.blood     Concurrent connect scan with timeouts       needs { Net, Clock, Tasks }
  detect/           Banners, probes, TLS, signatures            needs { Net, Clock }
  detect/ai.blood   MCP, A2A, model servers, vector DBs         needs { Net, Clock }
  output.blood      NDJSON / human / field projection
  schema.blood      JSON Schema and describe
```

Blood's effect system makes the capabilities auditable: `output.blood` cannot open sockets, and no module touches the filesystem.

## 8. Safety

- Refuses public ranges larger than `/24` without `--i-have-authorization`.
- `--scope <file|cidr>`: an allowlist; anything outside it is rejected with `E_SCOPE`.
- Default rate limit that is conservative, so it does not saturate networks.
- `BMAP_SCOPE` (environment variable) lets the operator set the scope ahead of time. When it is set, flags can only narrow it, never widen it.

## 9. CI / Releases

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

## 10. Roadmap

- **v0.1**: TCP connect scan, NDJSON, banners, `describe`/`schema`, CI on every platform.
- **v0.2**: Active probes, TLS, `--fields`, `--budget`.
- **v0.3**: AI agent and service discovery (`--detect agents`).
- **v0.4**: UDP for common services (DNS, SNMP, NTP), plus IPv6.

## 11. Open questions (depend on the compiler)

- Socket API and timeouts in Blood's stdlib.
- Concurrency model (`Tasks`: work stealing? async?).
- Cross-compilation targets (Android/Termux, Intel macOS, musl).
- TLS: is there a pure-Blood implementation, or do we parse only the ServerHello and certificate?
