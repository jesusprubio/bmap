# bmap

**The first port and service scanner built for AI agents.**

Written in [Blood](https://blood-lang.org): a safe systems language with zero `unsafe` and typed effects. The name follows the Blood tools family (`bgrep`, `bfd`, `bdu`, `bjq`, `bawk`): `bmap` is to `nmap` what `bfd` is to `fd`.

> **Status: design phase.** The Blood compiler is not public yet. Code and CI builds come when it ships.
> The design lives in [`docs/DESIGN.md`](docs/DESIGN.md).

## Why "for agents"?

Classic scanners (nmap, masscan, rustscan) are built for humans. Their output is meant to be read by a person, they show progress bars, and their flags have grown over decades. An agent has to parse that text, guess what failed, and spend a lot of tokens doing it.

bmap turns this around:

| | Classic scanners | bmap |
|---|---|---|
| Output | Text for humans | NDJSON by default: one JSON event per line, with a versioned schema |
| Errors | Free text on stderr | Typed errors (`code`, `message`, `hint`) and stable exit codes |
| Discovery | `man` page | `bmap schema` and `bmap describe` return the contract as JSON |
| Integration | Needs wrappers (MCP servers around nmap) | None needed: the CLI itself is the agent interface. Any agent with a shell can use it |
| Tokens | Very verbose | Compact output, `--fields` to project fields, summary at the end |
| Safety | Anything goes | Explicit scope, safe defaults, built-in rate limiting |
| Streaming | Results at the end | Each open port is emitted as it is found |
| AI on the network | Not detected | `--detect agents`: finds MCP servers, A2A agents, Ollama/vLLM/OpenAI-compatible APIs, and vector DBs, and flags the ones without auth |

## Example (target interface)

```console
$ bmap scan 192.0.2.10 --ports top100
{"v":1,"type":"start","targets":1,"ports":100,"ts":"2026-12-17T10:00:00Z"}
{"v":1,"type":"port","host":"192.0.2.10","port":22,"proto":"tcp","state":"open","service":{"name":"ssh","product":"OpenSSH","version":"9.6","confidence":0.98},"rtt_ms":12}
{"v":1,"type":"port","host":"192.0.2.10","port":443,"proto":"tcp","state":"open","service":{"name":"https","tls":{"version":"1.3","cn":"example.org"},"confidence":0.95},"rtt_ms":14}
{"v":1,"type":"summary","open":2,"closed":97,"filtered":1,"duration_ms":842,"exit":0}
```

## Platforms (target)

macOS (arm64, x86_64), Linux (x86_64, arm64), Windows (x86_64), and Android/Termux (arm64). Final support depends on the platforms the Blood compiler supports.

## Builds

GitHub Actions will build binaries for every pull request (downloadable artifacts for testing changes), every `v*` tag, and every release (binaries and `SHA256SUMS` attached).

## Responsible use

Only scan systems you own or are authorized to test. bmap refuses public ranges larger than `/24` unless you pass `--i-have-authorization`.
