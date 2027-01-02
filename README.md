# bmap

**The first network mapper built for (and by) AI agents.** The goal is one tool for IP networks, from ARP to the application layer (TCP, UDP, SCTP, HTTP, SIP, DNS…). It maps; it never attacks, and it has no intrusive mode.

Written in [Blood](https://blood-lang.org): a safe systems language with zero `unsafe` and typed effects. The name follows the Blood tools family (`bgrep`, `bfd`, `bdu`, `bjq`, `bawk`): `b` for Blood, `map` for what it does.

> **Status: v0.2.6.** What works today: TCP connect scans, UDP scans with payloads, host discovery over TCP and ping, all of it over IPv4 and IPv6, service banners, and the whole agent contract (typed errors, scope guards, budgets, `describe`, `schema`). Planned: application probes, AI discovery, local discovery (mDNS, SSDP…), and raw packets (ARP, NDP, SYN…). See the [issues](https://github.com/jesusprubio/bmap/issues). Blood is pre-alpha, and so is bmap.

## Install

One line for Linux (x86_64 and arm64), macOS (arm64 and x86_64) and Android with Termux (arm64). It picks the binary for your platform, checks its checksum and needs no root:

```sh
curl -fsSL https://github.com/jesusprubio/bmap/releases/latest/download/install.sh | sh
```

It installs in `~/.local/bin`, or in `$PREFIX/bin` in Termux; set `BMAP_INSTALL_DIR` before `sh` to change it. For another version, end the line with `sh -s -- --version 0.2.0`. Run it again to update.

The binaries are also in the [releases](https://github.com/jesusprubio/bmap/releases), and every pull request and every push to `main` builds them too: open the run in the Actions tab and download the artifact for your platform. To build from source, install [Blood](https://github.com/anomalyco/blood) 0.0.30 and run `blood build --release -o bmap`.

## Try it

```console
$ bmap scan 192.0.2.10 --ports 22,80 --only all
{"v":1,"type":"start","targets":1,"ports":2,"ts":"2026-12-23T12:10:57.606Z","techniques":["tcp-connect:80,443","connect"],"args":["scan","192.0.2.10","--ports","22,80","--only","all"]}
{"v":1,"type":"host","host":"192.0.2.10","ip":"192.0.2.10","state":"up","technique":"tcp-connect:80,443","reason":"connect-refused"}
{"v":1,"type":"port","host":"192.0.2.10","port":80,"proto":"tcp","state":"closed","technique":"connect","reason":"connect-refused","rtt_ms":12}
{"v":1,"type":"port","host":"192.0.2.10","port":22,"proto":"tcp","state":"open","technique":"connect","reason":"connect-ok","rtt_ms":12,"service":{"name":"ssh","product":"OpenSSH","version":"9.6p1","banner":"SSH-2.0-OpenSSH_9.6p1 Ubuntu-3","confidence":0.99,"method":"banner"}}
{"v":1,"type":"summary","open":1,"closed":1,"filtered":0,"hosts_up":1,"duration_ms":58,"partial":false,"exit":0}
```

```console
$ bmap discover 192.168.1.0/24              # which hosts are up
$ bmap discover 192.168.1.0/24 --discover icmp-echo  # the same with pings
$ bmap scan 2001:db8::10 fe80::1%eth0      # IPv6 works everywhere
$ bmap scan 10.0.0.0/24 -p all --budget 5m  # stops cleanly after five minutes
$ bmap scan - < hosts.txt > results.ndjson  # targets from a file, results to a file
$ bmap scan 10.0.0.0/24 --profile polite    # slow and gentle; also --profile fast
$ bmap discover 10.0.0.0/24 --rdns --resolver 10.0.0.1  # with DNS names
$ bmap scan 10.0.0.5 -p T:22,U:53,161       # TCP and UDP, with a payload for each known port
$ bmap scan 10.0.0.5 -p U:9999 --payload hex:deadbeef  # or choose what to send
$ bmap scan 10.0.0.5 --human                # text for people
$ bmap describe                             # the whole CLI as JSON
```

### Try it in Termux

It needs a 64-bit ARM phone and [Termux](https://termux.dev), without root. Install it with [the same line](#install) as everywhere else.

Then check it. The first two need no network; for the others, join a Wi-Fi network of yours and write its addresses:

```sh
bmap version
bmap scan 127.0.0.1 -p T:1,U:1 --discover none --only all  # both ports closed
bmap discover 192.168.1.0/24                               # the devices that are up
bmap scan 192.168.1.1 -p T:53,80,443,U:53 --only all       # the router
```

`bmap version` says `"platform":"linux"`, because Android is Linux underneath. The Android binary is built in CI, but nobody has confirmed it on a device yet: if a step fails, open an issue with its output, the phone model and the Android version. To remove it, delete `$PREFIX/bin/bmap`.

## Why "for agents"?

Classic scanners are built for humans. Their output is meant to be read by a person, they show progress bars, and their flags have grown over decades. An agent has to parse that text, guess what failed, and spend a lot of tokens doing it.

bmap turns this around:

| | Classic scanners | bmap |
|---|---|---|
| Output | Text for humans | NDJSON by default: one JSON event per line, with a versioned schema |
| Errors | Free text on stderr | Typed errors (`code`, `message`, `hint`) and stable exit codes |
| Discovery | `man` page | `bmap schema` and `bmap describe` return the contract as JSON |
| Integration | Needs wrappers (MCP servers around the scanner) | None needed: the CLI itself is the agent interface. Any agent with a shell can use it |
| Tokens | Very verbose | Compact output, `--fields` to project fields, summary at the end |
| Safety | Anything goes | Explicit scope, safe defaults, built-in rate limiting |
| Streaming | Results at the end | Each open port is emitted as it is found |
| Coverage | One tool per layer (port scanners, ARP scanners, SIP scanners) | One tool and one output format for every layer. The status above says which ones work today |
| UDP probes | Fixed probe lists | The agent chooses what to send per port (`--payload U:5060=builtin:sip-options`, `hex:`, `text:` with placeholders), from an MIT library written from the RFCs (`bmap payloads`) |
| Explainable results | Flags to learn | Every result says which `technique` produced it and the `reason` for its state |
| AI on the network | Not detected | Planned: `--detect agents` finds MCP servers, A2A agents, Ollama/vLLM/OpenAI-compatible APIs, and vector DBs, and flags the ones without auth |

## Platforms

| Platform | State |
|---|---|
| Linux x86_64 and arm64 | Static binary, no dependencies. Every test case runs in CI |
| macOS arm64 | Built and tested in CI |
| macOS x86_64 | Built in CI and tested there with Rosetta, not on an Intel Mac |
| Android / Termux arm64 | Built in CI, not tested on a device yet. [How to try it](#try-it-in-termux) |
| Windows | Not available yet: when last tried, with compiler 0.0.21, closed ports look filtered and pings do not work |

Nothing needs root today, except pings (`--discover icmp-echo`) on the few Linux systems that do not allow them to every user. `bmap techniques` lists what the installed version can do.

## Built by agents

bmap is written by AI coding agents, with a human deciding the direction and reviewing every change. The rules they follow live in [`AGENTS.md`](AGENTS.md). Changes are accepted by a fail-closed gate, not by trust: literal test cases pin down the behaviour, and anything the gate cannot verify is rejected. See [How changes are accepted](docs/DESIGN.md#10-how-changes-are-accepted-fail-closed).

## Tests

```sh
make test              # checks, unit tests and literal cases
make up                # start real services with Docker (SMTP, POP3, HTTP, SSH, MySQL, DNS)
make test-integration  # scan them, and run the cases of the closed network
make down              # remove them
```

They need only Blood 0.0.30 in the `PATH`: the checks and the test runner are written in Blood too, in `tools/`. `make test` does not use Docker, and skips the cases that need a closed network. On Linux, `make test-integration` runs them in a container; `make test-lab` runs only those.

## Responsible use

Only scan systems you own or are authorized to test. bmap refuses more than 256 public addresses (an IPv4 `/24`, an IPv6 `/120`) unless you pass `--i-have-authorization`, sends at most 1000 probes per second by default, and never leaves the allowlist in `BMAP_SCOPE`.
