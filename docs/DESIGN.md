# bmap — Design

Goal: the reference network mapper for AI agents: IP networks (layer 2 to application), Wi-Fi, and Bluetooth. bmap **maps**: it finds and identifies what is there. It does not attack, crack, or exploit.

Every decision is checked against one question: *can an agent use it correctly on the first try, with as few tokens as possible?*

## 1. Principles

1. **Machine-readable output first.** NDJSON on stdout by default. Human output (`--human`) is optional.
2. **Versioned contract.** Every event carries `"v"`. Breaking changes bump the version, and `bmap schema` returns the JSON Schema.
3. **Self-describing.** `bmap describe` returns commands, flags, defaults, and examples as JSON. An agent never needs the man page.
4. **Typed errors.** `{"type":"error","code":"E_SCOPE","message":"...","hint":"..."}` plus stable exit codes.
5. **Streaming.** Each result is emitted as soon as it is known, so an agent can stop early.
6. **Deterministic and non-interactive.** No prompts and no TTY output. The plan of a run (which probes, and in which order they are handed to the workers) depends only on the arguments. Events are printed as probes finish (principle 5), so their order is only reproducible with `--concurrency 1`.
7. **Safe by default.** Explicit scope, rate limiting, and protection against scanning out of scope.
8. **The CLI is the interface.** No MCP server or other wrapper: any agent with a shell already knows how to run a command and read JSON. A wrapper would add a dependency, a process, and tokens (tool definitions in context) without adding anything.
9. **Least privilege.** The default techniques need no root (TCP connect, UDP, application probes), so they work in Termux and in containers. Raw-packet techniques (ARP, SYN, ICMP…) are used only when asked for and when the process has the privileges; otherwise bmap fails with `E_PRIVILEGE` and a hint, never silently falls back. Blood's effects (`needs { Net, Clock, Tasks }`) guarantee the binary does not touch `Fs` unless asked to.
10. **Traditional techniques, agent-friendly output.** bmap covers the classic techniques at every layer (section 6). What changes is the output: every result says which technique produced it and why (`technique`, `reason`), so an agent can reason about it without knowing scanner internals.
11. **Map only.** bmap never deauthenticates, injects, cracks, guesses credentials, pairs, logs in, or exploits, and it does not check for vulnerabilities. Wireless mapping is passive by default. `--intrusive` only widens *discovery* (enumeration), never goes beyond mapping.

## 2. Commands

| Command | What it does |
|---|---|
| `bmap scan <targets>` | Port scan plus service detection |
| `bmap discover <targets>` | Host discovery only (ARP, ICMP, TCP/UDP pings), no port scan |
| `bmap probe <host:port>` | Detailed fingerprint of a single port |
| `bmap wifi` | Maps Wi-Fi networks (access points) and, with a monitor-mode adapter, client devices |
| `bmap bt` | Maps Bluetooth Classic and Bluetooth Low Energy devices |
| `bmap payloads [name]` | Built-in payload library as JSON: name, protocol, ports, bytes, description, and the specification it was written from |
| `bmap techniques` | Techniques available on this platform with the current privileges, as JSON |
| `bmap describe` | The CLI contract as JSON (its schema: `schema/v1/describe.schema.json`) |
| `bmap schema [event]` | JSON Schema for the events: the content of `schema/v1/event.schema.json`, in one line to save tokens |
| `bmap version` | `{"version":"…","commit":"…","schema":1,"platform":"…"}`. `commit` is the one that was built (in a pull request, GitHub's merge commit), and `unknown` in builds made outside CI |

### Main `scan` flags

This section describes the full design. `bmap describe` says what the installed version accepts; the rest is refused with `E_UNSUPPORTED` or `E_USAGE`, never ignored.

- Targets: IP, CIDR, hostname, or ranges (`10.0.0.1-20`). `-` reads from stdin.
- `--ports` / `-p`: `22,80,443`, `1-1024`, `top100` (default, our own list), `all`; `top1000` once we have our own measurements. Prefix with `T:`, `U:` or `S:` to mix protocols (`T:22,80,U:53,161`). `top100` is a list of TCP ports, so `U:top100` is refused.
- `--technique` / `-t`: one or more port scan techniques (section 6.3). By default, the ports decide: `connect` for TCP and `udp` for UDP. When given, it must match them: UDP ports without `udp`, or the other way round, are `E_USAGE`.
- `--discover`: host discovery techniques (section 6.1). Default: `arp` on the local segment when privileged, otherwise `tcp-connect:80,443`. `none` treats every host as up.
- `--timeout` (default `1500ms`; a bare number is milliseconds), `--retries <n>` after a timeout (default 1), `--concurrency <n>` (default 200, at most 240: each connection holds one of the runtime's threads), `--rate <probes per second>` (default 1000).
- IPv6 works wherever IPv4 does: targets, `--exclude`, `--scope`, `BMAP_SCOPE`, `--resolver`, `--rdns`, discovery, scans and payloads. Networks are `2001:db8::/120` and ranges `2001:db8::1-2001:db8::2f`, or `2001:db8::1-2f`, where the end is the last group: one to four hexadecimal digits, and nothing else. A network with more than 16777216 addresses, such as a `/64`, is refused with `E_TARGET`, because it cannot be tried address by address.
- A link-local address (`fe80::/10`) needs its zone, the interface it is on: `fe80::1%eth0`, `fe80::%eth0/120`. The zone stays in `host` and `ip`. A rule without a zone covers every one, and a zone in any other address is refused, also in `--resolver`.
- `--exclude <targets>`, `--exclude-ports <ports>`. Addresses are compared by value: any spelling of an IPv6 address matches, also when DNS gave it, and an IPv4-mapped one (`::ffff:10.0.0.1`) is that IPv4 host.
- `--profile polite|normal|fast`: speed by name. It only sets defaults: `--rate`, `--concurrency` and `--timeout` override it wherever they are written.
- `--seed <n>`: shuffles hosts and ports, always the same way for the same seed. Without it they go in natural order. Either way this is the order in which probes are handed to the workers. With more than one worker, neither the order in which packets leave nor the order of the events is promised: compare runs by host, port and protocol, not by line.
- `--resolver <address[:port]>`: DNS servers to ask instead of the system resolver. `--ip-version 4|6|4,6` and `--all-ips` choose which addresses of a hostname to scan. `--rdns` adds PTR names to `host` events; it needs `--resolver`, because the standard library has no reverse lookups.

There is no `@file` and no `-o <file>`: `bmap scan - < hosts.txt > results.ndjson` does the same, and bmap needs no access to the filesystem.
- `--detect none|banner|full|agents` (default `banner`).
- `--payload [<port-spec>=]<payload>`: what to send to UDP ports (later also to TCP ports after connecting; until then `T:` is refused). Repeatable. See section 6.5.
- `--show-response`: adds the first bytes of each reply (`response`, hex) to the `port` event.
- `--intrusive`: allows techniques that go beyond fingerprinting (enumeration, idle scan). Off by default.
- `--fields host,port,service.name`: trims `host` and `port` events to those top-level fields, to save tokens. `start`, `error` and `summary` stay whole.
- `--only open`: emit only open ports (default `open`; use `all` to include closed and filtered).
- `--budget`: hard time limit (`30s`, `5m`; a bare number is seconds). It counts from the start, so it covers name lookups and banners too. When it runs out, emit `E_BUDGET` and a `summary` with `"partial":true`. One exception: the system resolver cannot be interrupted, so a lookup in progress ends first; with `--resolver` the limit is exact. SIGINT and SIGTERM also end with a partial summary.
- `--human`: text for people, with the same information: one line per event, printed as soon as it is known. Lines are not grouped by host, because that would hold results back; each one names its host.

## 3. Events (schema v1)

| `type` | Fields |
|---|---|
| `start` | `targets`, `ports`, `ts`, `args` |
| `host` | `host`, `ip`, `state` (`up`/`down`/`unknown`), `mac?`, `vendor?`, `technique`, `reason` |
| `port` | `host`, `ip?` (when `host` is a name), `port`, `proto` (`tcp`/`udp`/`sctp`), `state` (`open`/`closed`/`filtered`/`unfiltered`/`open|filtered`/`closed|filtered`), `technique`, `reason`, `service?`, `ai?`, `rtt_ms` |
| `wifi_network` | `bssid`, `ssid` (or `hidden`), `band`, `channel`, `freq_mhz`, `width_mhz`, `signal_dbm`, `security`, `wps?`, `vendor?`, `standards?`, `technique` |
| `wifi_client` | `mac`, `random_mac`, `bssid?` (associated AP), `probed_ssids?`, `signal_dbm`, `vendor?`, `technique` |
| `bt_device` | `address`, `address_type`, `kind` (`classic`/`le`/`dual`), `name?`, `class?`, `appearance?`, `services?`, `manufacturer?`, `tx_power_dbm?`, `signal_dbm`, `connectable`, `technique` |
| `error` | `code`, `message`, `hint?`, `host?`, `port?` |
| `summary` | `open`, `closed`, `filtered`, `open_filtered?` (UDP ports that said nothing), `hosts_up`, `duration_ms`, `partial`, `exit` |

`service`: `name`, `product?`, `version?`, `tls?{version,cn,san,alpn}`, `banner?` (truncated to 256 bytes, escaped), `confidence` (0–1), `method` (`banner`/`probe`/`port-guess`), and per-protocol details (`http?`, `sip?`, `dns?`, `snmp?`, … see section 6.4).

`reason` explains the state in one token, e.g. `syn-ack`, `rst`, `no-response`, `icmp-port-unreachable`, `icmp-admin-prohibited`, `udp-response`, `arp-reply`, `echo-reply`, `connect-ok`, `connect-refused`, `timeout`. The ambiguous states (`open|filtered`, `closed|filtered`) are reported as such instead of guessing.

The JSON Schema lives in [`schema/v1/event.schema.json`](../schema/v1/event.schema.json). Example outputs live in `tests/fixtures/`, and CI validates them against the schema on every pull request (`scripts/check.py`, section 10). `bmap schema` prints this same file.

## 4. Exit codes

| Code | Meaning |
|---|---|
| 0 | Completed (with or without open ports) |
| 1 | Completed with partial errors (some hosts unreachable) |
| 2 | Invalid usage (flags or targets) |
| 3 | Out of scope or refused for safety |
| 4 | Stopped early by the budget, SIGINT or SIGTERM (partial results) |
| 5 | Internal error |
| 6 | Technique not available (missing privileges or unsupported platform) |

Error codes (`error.code`):

| Code | Meaning |
|---|---|
| `E_USAGE` | Invalid flags or arguments |
| `E_TARGET` | Invalid target (bad IP, CIDR, or range) |
| `E_RESOLVE` | Hostname could not be resolved |
| `E_SCOPE` | Target out of scope or refused for safety |
| `E_UNREACHABLE` | Host or network unreachable |
| `E_BUDGET` | Time budget exhausted |
| `E_PRIVILEGE` | The technique needs privileges the process does not have (root, `CAP_NET_RAW`, Npcap) |
| `E_UNSUPPORTED` | Not available in this version or on this platform |
| `E_INTERNAL` | A probe could not be sent (for example, out of sockets), or a bug in bmap |

## 5. Service detection order

1. **Passive banner**: read up to N bytes after connecting (SSH, FTP, SMTP, POP3, IMAP, MySQL, Redis…).
2. **Active probes**: small built-in table of probes (HTTP `HEAD /`, TLS ClientHello, Redis `PING`, Memcached `version`, …), tried in order of likelihood for the port.
3. **TLS**: version, CN/SAN, and ALPN. Inside TLS, apply HTTP detection again.
4. **Fallback**: guess from the well-known port, with low `confidence` and `method:"port-guess"`.

Section 6.4 lists the protocols and probes.

## 6. Techniques by layer

bmap covers the traditional techniques of the classic scanners, from layer 2 to the application layer. Each one has a stable name (used in `--technique`, `--discover`, and the `technique` field of the output).

The **Priv.** column says whether raw packets are needed (root or `CAP_NET_RAW` on Linux/macOS/Termux with root, Npcap on Windows). `bmap techniques` reports which ones are usable right now.

### 6.1 Host discovery (layers 2 and 3)

| Technique | How it works | Priv. |
|---|---|---|
| `arp` | ARP who-has on the local IPv4 segment. The most reliable method on a LAN; also returns MAC and vendor (OUI) | Yes |
| `ndp` | IPv6 Neighbor Solicitation (the IPv6 equivalent of ARP) | Yes |
| `arp-cache` | Reads the OS neighbor table (`ip neigh`, `/proc/net/arp`, `GetIpNetTable`). Passive, sends nothing | No |
| `icmp-echo` | ICMP echo request (ping), and ICMPv6 for IPv6 | No* |
| `icmp-timestamp` | ICMP timestamp request, often allowed when echo is blocked | Yes |
| `icmp-netmask` | ICMP address mask request (legacy hosts) | Yes |
| `tcp-syn:<ports>` | SYN to a few ports; any SYN-ACK or RST means the host is up | Yes |
| `tcp-ack:<ports>` | ACK to a few ports; an RST means the host is up (gets through stateless filters) | Yes |
| `tcp-connect:<ports>` | Full `connect()`; success or refusal means the host is up | No |
| `udp:<ports>` | UDP datagram; a reply or ICMP port unreachable means the host is up | No |
| `sctp-init:<ports>` | SCTP INIT ping | Yes |
| `ip-proto` | IP packets with different protocol numbers; any reply means the host is up | Yes |

\* `icmp-echo` uses the datagram ICMP sockets that macOS gives to everyone, and Linux to the groups in `net.ipv4.ping_group_range` (every group in most distributions). Outside that range it needs root or `CAP_NET_RAW`, and without them bmap refuses with `E_PRIVILEGE` before sending anything, DNS queries included: it never falls back to another technique. It does not need libpcap, and it does not run the `ping` of the system, whose options and output differ between platforms. `tcp-connect` is still the default, because many hosts drop pings. A future Windows build needs its own function here (`IcmpSendEcho2`).

`tcp-connect` takes TCP ports only; a `U:` or `S:` one is refused. The events name the ports in order, with runs as ranges (`tcp-connect:80,443,8000-8100`), however `--discover` was written.

### 6.2 Local discovery and multicast (layer 2 and application)

| Technique | What it finds | Priv. |
|---|---|---|
| `mdns` | Bonjour/Avahi services (`_services._dns-sd._udp.local`) | No |
| `ssdp` | UPnP devices (`M-SEARCH`): routers, TVs, printers | No |
| `llmnr` / `nbns` | Windows names (LLMNR, NetBIOS Name Service) | No |
| `ws-discovery` | WS-Discovery devices (printers, cameras) | No |
| `dhcp` | DHCP servers on the segment (DHCPINFORM / DISCOVER without accepting the lease) | Yes |

### 6.3 Port scanning (layer 4)

| Technique | How it works and how to read it | Priv. |
|---|---|---|
| `connect` | Full TCP `connect()`. open = connected, closed = refused, filtered = timeout. **Default** | No |
| `syn` | Half-open: SYN, then RST after the SYN-ACK. Faster and does not complete the connection | Yes |
| `fin`, `null`, `xmas` | Packets with FIN, no flags, or FIN+PSH+URG (RFC 793). No reply = `open|filtered`, RST = `closed`. Do not work against Windows | Yes |
| `maimon` | FIN+ACK; some BSD systems drop it when the port is open | Yes |
| `ack` | Maps firewall rules: RST = `unfiltered`, no reply = `filtered`. Does not tell open from closed | Yes |
| `window` | Like `ack`, but reads the TCP window of the RST to tell open from closed on some systems | Yes |
| `idle` | Idle/zombie scan: infers the state through the IP ID of a third host. Requires `--intrusive` and `--zombie <host>` | Yes |
| `udp` | Empty datagram, or the protocol payload when known (DNS, SNMP, NTP, SIP…). Reply = open, ICMP unreachable = closed, nothing = `open|filtered` | No** |
| `sctp-init` | SCTP INIT: INIT-ACK = open, ABORT = closed | Yes |
| `sctp-cookie-echo` | SCTP COOKIE ECHO: no reply = `open|filtered`, ABORT = closed | Yes |
| `ip-proto` | Which IP protocols (TCP, UDP, ICMP, GRE, ESP…) the host supports | Yes |

\** Without privileges, `udp` reads the ICMP errors that the system reports to a connected socket. Linux and macOS report "port unreachable".

How `udp` works, and what it cannot know:

- Each attempt uses a new socket connected to the target, so the system drops datagrams from anyone else. An empty answer is an answer. An answer that arrives after `--timeout` is lost.
- Silence is `open|filtered`, never a guess. By default only `open` ports are printed, so the summary counts the silent ones in `open_filtered`.
- Many hosts limit how many ICMP errors they send (Linux, by default, to about one per second for each peer after a short burst). Closed ports beyond that limit look silent, so a scan of many ports of one host reports them as `open|filtered`. A lower `--rate` or more `--retries` recovers some. Pacing itself to that limit is still to do.
- Hosts are found with `tcp-connect` first. A host that answers only over UDP needs `--discover none`.
- "Protocol unreachable" is `filtered` with `icmp-proto-unreachable`. "Host unreachable" is treated as in `connect`, below.
- macOS does not send an empty datagram through a connected socket, so there it leaves just before connecting. An ICMP error that comes back faster than that, which only a local target can do, is lost and the attempt counts as silent.

How `connect` treats the less obvious answers:

- "Host unreachable" for one port of a host that answers on another is a firewall: the port is `filtered` with `icmp-host-unreachable`. If the host never answers, it is one `E_UNREACHABLE` error for the host.
- When a machine scans itself, a socket can connect to itself if its own port happens to be the target port. bmap notices it and asks again, so it is not reported as open.

### 6.4 Application layer (service detection)

After a port is found open, bmap identifies the service with a passive banner, protocol probes, or both. The goal is to identify and fingerprint. Enumerating more of what is there requires `--intrusive`; nothing goes beyond mapping (principle 11).

| Protocol | Default probe | Extra fields | With `--intrusive` |
|---|---|---|---|
| HTTP/HTTPS | `GET /` (and `HEAD`), follows no redirects off-target | `http{status,server,title,powered_by,redirect}` | Common paths (`/robots.txt`, `/.well-known/*`, admin panels) |
| TLS (any port) | ClientHello, reads the certificate | `tls{version,cn,san,alpn,issuer,not_after}` | Supported versions and cipher suites |
| SIP (UDP/TCP 5060, TLS 5061) | `OPTIONS` | `sip{user_agent,server,allow,methods}` | Extension enumeration (`REGISTER`/`INVITE` with no call), like classic SIP auditing tools |
| DNS (53) | `version.bind` CHAOS, query for `.` | `dns{version,recursion}` | Zone transfer attempt (`AXFR`) |
| SNMP (161/udp) | SNMPv3 engine ID discovery (no credentials) | `snmp{version,engine_id}` | — |
| NTP (123/udp) | `version` mode 3 query | `ntp{stratum,version}` | — |
| SSH | Banner | `ssh{version,kex,hostkey_types}` | — |
| SMB/NetBIOS (445/139) | Negotiate | `smb{dialects,signing,os}` | — |
| RDP (3389) | `X.224` connection request | `rdp{nla,tls}` | — |
| FTP/SMTP/POP3/IMAP | Banner plus `FEAT`/`EHLO`/`CAPA` | `capabilities` | — |
| MySQL/PostgreSQL/Redis/MongoDB/Memcached | Handshake or `PING`/`version` | `version`, `auth` | — |
| MQTT / CoAP / Modbus / BACnet | CONNECT / `GET /.well-known/core` / read device ID / Who-Is | Device info | — |
| RTSP | `OPTIONS` | `rtsp{server,methods}` | — |
| AI services | See section 7 | `ai{…}` | — |

Signatures and probes live in a data file embedded at compile time, readable and easy to extend.

### 6.5 Custom payloads

UDP services usually ignore an empty datagram, so a UDP scan is only as good as the bytes it sends. bmap lets the caller choose them, so an agent can send whatever fits the service it is looking for.

```console
$ bmap scan 10.0.0.5 -p U:5060 --payload builtin:sip-options
$ bmap scan 10.0.0.5 -p U:9999 --payload hex:deadbeef
$ bmap scan 10.0.0.0/24 -p U:53,5060,9999 --payload U:9999=text:'HELLO {host}\r\n' --payload U:5060=builtin:sip-options
```

This version sends payloads to UDP ports only. Payloads for TCP ports are refused with `E_UNSUPPORTED`.

**Syntax:** `--payload [<port-spec>=]<payload>`, repeatable.

- `<port-spec>`: the same syntax as `--ports` (`U:5060`, `U:5060-5070`, `T:8080`), so a bare number is a TCP port. Without it, the payload applies to every scanned UDP port.
- `<payload>`:
  - `hex:<bytes>`: raw bytes in hex.
  - `b64:<bytes>`: raw bytes in base64.
  - `text:<string>`: UTF-8 text with escapes (`\r`, `\n`, `\t`, `\\`, `\xNN`) and placeholders.
  - `builtin:<name>`: an entry of the built-in library (`bmap payloads` lists them).
  - No `@<file>`: pass the bytes as `hex:` or `b64:` (`--payload b64:$(base64 -w0 probe.bin)`).
  - `empty`: an empty datagram (the classic behaviour).

**Placeholders** (in `text:` and in built-in text payloads): `{host}` (target), `{port}` (target port), `{lhost}` / `{lport}` (local address and port of the socket), `{rand_hex:N}` (N random hex digits, new for each probe). Needed by protocols that carry addresses, such as SIP.

- `{host}` is the target as it was given, so it can be a name. IPv6 addresses go in brackets, as in URLs, and without their zone.
- `{lhost}` is the unspecified address (`0.0.0.0` or `[::]`) when the system does not tell which one it uses.
- A misspelt placeholder is an error. Other braces are plain text, so JSON needs no escaping; `\x7b` writes a literal `{`.

**Which payload is sent**, from highest to lowest priority:

1. A `--payload` whose `<port-spec>` matches the port. If several do, the last one.
2. A `--payload` without `<port-spec>`. If there are several, the last one.
3. The built-in payload for that port (`data/payloads.json`), if any.
4. An empty datagram.

A `--payload` that no scanned port would get is an error, never ignored.

Every `port` event reports what was sent: `"payload":{"source":"custom|builtin|empty","name":"…","size":N}`, so the agent always knows which probe produced which answer.

**Limits:** at most 1400 bytes after expanding placeholders (one datagram, no IP fragmentation). It is checked before any probe leaves, for the longest target and the longest port number that would get the payload; the local port, not known yet, counts as five digits. Rate limiting and scope rules apply as usual. The custom payload is the caller's choice and responsibility; bmap's own library only contains discovery requests.

**Built-in library** (`data/payloads.json`, schema in `schema/v1/payloads.schema.json`): written by us from the public specifications (RFCs and protocol documents), each entry with its reference, under the project's MIT license. CI checks the format, the hex, the placeholders, and the size, and each entry was checked by parsing it with an independent implementation (dnspython, scapy, pysnmp).

| Name | Proto/port | What it asks |
|---|---|---|
| `dns-version-bind` | udp/53 | `version.bind` TXT, CHAOS class |
| `ntp-client` | udp/123 | NTPv4 client request |
| `snmp-v3-discovery` | udp/161 | SNMPv3 engine discovery, no credentials |
| `sip-options` | udp/5060 | SIP `OPTIONS` |
| `ssdp-msearch` | udp/1900 | Unicast SSDP `M-SEARCH` |
| `mdns-services` | udp/5353 | DNS-SD service types |
| `netbios-nbstat` | udp/137 | NetBIOS node status |
| `coap-well-known-core` | udp/5683 | CoAP `GET /.well-known/core` |
| `memcached-version` | udp/11211 | `version` (not `stats`, to keep replies small) |
| `http-get` | tcp/80, 8000, 8080, 8888 | `GET /` |

**Our own data.** Payloads, signatures, and port lists are written by us from public specifications and our own measurements, so everything ships under the project's MIT license. bmap does not copy, translate, or derive from other scanners' databases.

### 6.6 Wi-Fi (802.11)

| Technique | What it maps | Needs |
|---|---|---|
| `wifi-scan` | Networks seen by the OS scan: SSID, BSSID, band, channel, width, signal, security (Open/WEP/WPA/WPA2/WPA3, Personal/Enterprise), WPS, vendor (OUI), 802.11 standards | OS Wi-Fi API. No root on most systems |
| `wifi-beacons` | Same as above, plus hidden networks and more detail (information elements), by listening to beacons and probe responses on every channel | Monitor-mode adapter, root |
| `wifi-clients` | Client devices: MAC (flagged when randomized), associated AP, SSIDs they probe for, signal | Monitor-mode adapter, root |

All Wi-Fi techniques are **passive** (`wifi-scan` uses the OS's normal active scan). No deauthentication, no frame injection, no handshake capture, no cracking.

### 6.7 Bluetooth

| Technique | What it maps | Needs |
|---|---|---|
| `ble-scan` | BLE advertisements: address and type (public/random), name, appearance, advertised service UUIDs, manufacturer data (company ID), TX power, signal, connectable | Bluetooth adapter. Passive scanning by default |
| `bt-inquiry` | Bluetooth Classic devices in discoverable mode: address, name, device class (phone, headset, computer…) | Bluetooth adapter |
| `ble-gatt` | Lists the GATT services and characteristics of a BLE device (read-only discovery: no pairing, no writes) | Connection to the device. Requires `--intrusive` |
| `bt-sdp` | Lists the SDP services of a Classic device (no pairing) | Requires `--intrusive` |

### 6.8 Wireless platform support

| | Linux | macOS | Windows | Android (Termux) |
|---|---|---|---|---|
| `wifi-scan` | nl80211 (netlink) | CoreWLAN | Native Wifi (WlanAPI) | `termux-wifi-scaninfo` (Termux:API) |
| `wifi-beacons`, `wifi-clients` | nl80211 + monitor mode | Not supported | Not supported | Not supported (without root and a compatible adapter) |
| `ble-scan`, `bt-inquiry` | HCI sockets or BlueZ (D-Bus) | CoreBluetooth | WinRT Bluetooth APIs | Not available through Termux:API |

Linux is the reference platform for wireless: everything goes through sockets (netlink and HCI), which fits Blood's `Net` effect best. The other platforms depend on how Blood reaches system APIs (section 13).

## 7. AI agent and service discovery (`--detect agents`)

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
{"v":1,"type":"port","host":"10.0.0.7","port":11434,"proto":"tcp","state":"open","technique":"connect","reason":"connect-ok","service":{"name":"ollama","version":"0.5.1","confidence":0.99,"method":"probe"},"ai":{"kind":"model-server","auth":false,"models":["llama3.1:8b"],"risk":"unauthenticated"}}
```

- `ai.kind`: `mcp-server`, `a2a-agent`, `model-server`, `agent-ui`, `vector-db`.
- `ai.auth`: whether it requires authentication (checked without credentials, and nothing is ever invoked).
- `ai.models` / `ai.tools`: loaded models, or tool names an MCP server exposes (listed, never called).
- `ai.risk`: a short label (`unauthenticated`, `exposed-tools`, `public-bind`), so an agent can prioritise.
- Probes are **read-only**: they list, they never call tools or generate tokens.
- `bmap scan 10.0.0.0/24 --detect agents` scans only the relevant ports (preset `ai`), which makes it fast.

## 8. Architecture (Blood)

```
src/
  main.blood        Entry point, target preparation, refusals
  cli.blood         Argument parsing
  address.blood     IPv4 and IPv6 addresses and ranges as numbers  no effects
  targets.blood     Targets as address ranges, never expanded    no effects
  scope.blood       Allowlists and the public range limit        no effects
  ports.blood       Port lists (ports_data.blood: our top100)    no effects
  techniques.blood  Technique names and what is implemented      no effects
  payload.blood     --payload, and which payload each port gets  no effects
  engine.blood      Probes, rate, retries, budget                needs { Net, Clock }
  icmp.blood        ICMP echo packets                            no effects
  system.blood      The three C functions that bmap declares     needs { System }
  order.blood       Shuffled order without a list (--seed)       no effects
  dns.blood         DNS client for --resolver and --rdns         needs { Net, Clock }
  scan.blood        Discovery and port scan workers, summary     needs { Net, Clock, Stdio, Signals, Tasks }
  banner.blood      Identifies a service by what it says first   no effects
  report.blood      NDJSON, human text, field projection         needs { Stdio }
  contract.blood    describe, schema, techniques, payloads       no effects
  generated.blood   The contract files, embedded by scripts/embed.py
```

Planned modules: `l2/`, `l3/`, `l4/` (raw techniques, SCTP), `local/` (multicast discovery), `app/` (protocol probes and AI discovery), `wifi/`, `bt/`.


bmap declares three C functions, for what the standard library does not offer: `socket()` for ICMP, `if_nametoindex()` for IPv6 zones, and `getsockname()` for `{lhost}`. They live in `src/system.blood` as the service `System`, so every function that can reach it says so, and the gate rejects any other. There are no C files and no `unsafe`.

Blood's effect system makes the capabilities auditable: `report.blood` cannot open sockets, and `package.blood` does not grant filesystem access to any module.

## 9. Safety

- Refuses more than 256 public addresses, an IPv4 `/24` or an IPv6 `/120`, without `--i-have-authorization`, per target and in total, so a large range cannot be passed in pieces.
- `--scope <targets>`: an allowlist; anything outside it is rejected with `E_SCOPE` before any probe. Hostnames are checked by every address they resolve to that would be scanned. `BMAP_SCOPE` also covers the servers in `--resolver`, which receive packets too. An allowlist that is empty or that bmap cannot read refuses everything.
- Default rate limit of 1000 probes per second, so it does not saturate networks.
- Intrusive techniques (enumeration, `idle`, zone transfers, GATT/SDP listing) need `--intrusive`. Without it, bmap only identifies services. No credential guessing or logins, even with `--intrusive`.
- Wireless: IP scope rules do not apply to radio, so wireless mapping is passive and read-only by default. `--redact` hashes client and device MAC addresses so the output can be shared without personal data.
- No evasion features (decoys, spoofed sources, fragmentation tricks): bmap is meant for authorized assessments, not for hiding.
- `BMAP_SCOPE` (environment variable) lets the operator set the scope ahead of time. When it is set, flags can only narrow it, never widen it.

## 10. How changes are accepted (fail-closed)

bmap is built by agents, so a change is accepted by checks, not by trust. The gate **fails closed**: anything it cannot verify, or does not recognise, is a failure.

**Literal test cases.** Behaviour is pinned down by data, not by test code. Each file in `tests/cases/` is one case (schema in `schema/v1/case.schema.json`): the arguments, environment and stdin, and the exact output expected (exit code plus every NDJSON event). There are no expressions, no fixtures generated at run time, and no test framework, so a case can be read and reviewed by a person or an agent in seconds.

```json
{"v":1,"name":"scope-public-range-refused","description":"A public range larger than /24 is refused before any packet is sent.","args":["scan","8.8.0.0/16"],"requires":["no-network"],"expect":{"exit":3,"events":[{"v":1,"type":"error","code":"E_SCOPE","message":"…","hint":"…"},{"v":1,"type":"summary","open":0,"closed":0,"filtered":0,"duration_ms":0,"partial":false,"exit":3}]}}
```

- Volatile fields (`ts`, `duration_ms`, `rtt_ms` by default) are listed in `expect.ignore`; everything else is compared exactly. Cases with `text` (for `--human`) or `json` (for commands that print one document) ignore only what they list.
- `requires` (`privileged`, `lab`, `linux`, `termux`…) says where a case can run. A runner that cannot meet it reports the case as **skipped, never as passed**.

**The gate** (`scripts/check.py`, run by CI on every pull request) rejects a change when:

1. Any schema, fixture, case, doc example or payload entry is invalid.
2. A case's expected events are not complete, valid events, or it does not end with exactly one `summary` whose exit code matches.
3. An error code or exit code in the schema is not pinned down by at least one case. The only exceptions are listed, with a reason, in the script (`E_INTERNAL` and exit 5: no input should cause them).
4. A file under `tests/` is not a known kind.

5. `data/describe.json`, the parser and the schema do not list the same flags, commands, exit codes and error codes, `describe` is not valid against its schema (a flag without a description is not), or a flag appears in no case.
6. `src/generated.blood` is not what the contract files produce.

**The runner** (`scripts/run_cases.py`) runs every case against the real binary on every platform, and validates each printed line against the schema. `scripts/lab.sh` gives it a closed network with a live host, a silent range, an unreachable host and a DNS server. Cases for a later version carry `since` and are reported as `pending`. The build fails if a case fails anywhere, or if it runs nowhere.

**Integration tests** check bmap against real servers instead of the runner's own listeners. `compose.yaml` starts Mailpit (SMTP, POP3, HTTP), OpenSSH, MySQL and CoreDNS (UDP), on high ports of 127.0.0.1 only. The cases are in `tests/integration/`, with the same format, and expect the exact banners, so the images are pinned: update the version and the case together. `make up` starts the services, `make test-integration` runs the cases and `make down` removes everything. CI runs them on linux-x86_64. A skipped case is a failure there, because no other machine runs it. They do not count for the coverage of the gate.

Still to do: check each module's effects (`needs { … }`) against section 8 automatically.

**Rules for agents** (also in `AGENTS.md`): every change in behaviour comes with new or updated cases in the same pull request; cases are never deleted or loosened to make a change pass without saying why in the pull request.

## 11. CI / Releases

- **`ci.yml`** (every PR and push): the gate, then `build.yml`.
- **`build.yml`**: check, lint, unit tests, build, cases, integration tests with Docker, and one downloadable artifact per platform.
- **`release.yml`** (tags `v*` and published releases): a tag runs the same builds and tests. A person publishes the release by hand, and the workflow then attaches the binaries and `SHA256SUMS` to it; it never creates one. The tag must match the version in `package.blood`.

| Target | Runner | State |
|---|---|---|
| linux-x86_64 (static, musl) | `ubuntu-latest` | Built, all cases, integration tests |
| linux-arm64 (static, musl) | `ubuntu-24.04-arm` | Built, all cases |
| macos-arm64 | `macos-latest` | Built, all cases but the lab ones |
| android-arm64 (Termux) | `ubuntu-latest` with the NDK | Built, not run |
| macos-x86_64 | | Compiler 0.0.19 fails ("unsupported relocation with subtraction expression") |
| windows-x86_64 | | No compiler binary yet |

Binaries are built with `BLOOD_CPU=generic`, because the default needs x86-64-v3 or Armv8.2.

## 12. Roadmap

Unprivileged techniques come first, because they work everywhere (Termux without root included).

- **v0.1.0**: `connect`, `tcp-connect` discovery, NDJSON, banners, `--fields`, `--budget`, scope guards, `describe`/`schema`/`techniques`/`payloads`, CI builds.
- **v0.2.0**: `udp` with the built-in payload library and `--payload` (custom payloads).
- **v0.2.2**: `icmp-echo` discovery, IPv6 everywhere, `commit` in `version`, a schema for `describe`.
- **v0.3.0**: application probes (HTTP, TLS, SIP, DNS, SNMP, NTP, SSH), `bmap probe`, `--show-response`, payloads for TCP ports, AI agent and service discovery (`--detect agents`), local discovery (`mdns`, `ssdp`, `llmnr`, `nbns`), `arp-cache`.
- **v0.4.0**: Raw-packet techniques: `arp`, `ndp`, `icmp-*`, `syn`, `ack`, `fin`/`null`/`xmas`, `window`, `maimon`, `ip-proto`, over IPv4 and IPv6.
- **v0.5.0**: Wi-Fi (`wifi-scan` on every platform, `wifi-beacons`/`wifi-clients` on Linux) and Bluetooth (`ble-scan`, `bt-inquiry`).
- **v0.6.0**: SCTP, `idle`, `--intrusive` modules (SIP extension enumeration, HTTP paths, AXFR…), more application protocols.

## 13. Open questions (depend on the compiler)

- **Raw sockets and packet capture** (main risk): the 0.0.19 stdlib has stream and datagram sockets only. Is there a way to reach `AF_PACKET`/BPF on Linux and macOS, raw IP sockets, and something like Npcap on Windows? If not, v0.4.0 depends on Blood adding it. Unprivileged techniques do not depend on it.
- **System APIs for wireless**: Linux works over sockets (netlink, HCI), but macOS (CoreWLAN, CoreBluetooth) and Windows (WlanAPI, WinRT) need system libraries. With "0 C files" and zero `unsafe`, does Blood have a safe way to call them?
- `IP_RECVERR` to read the ICMP errors that Linux does not report to a connected socket.
- Adaptive timeouts from the measured round trip, which `--profile` only approximates.
- Concurrency: `connect` holds a thread, and the pool has about 254. `std.sys.Poll` with non-blocking connects would allow thousands of probes in flight.
- Intel macOS and Windows builds, blocked on the compiler (section 11).
- TLS: is there a pure-Blood implementation, or do we parse only the ServerHello and certificate?
