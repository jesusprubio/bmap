# bmap — notes for coding agents

- Everything in this repository is written in English: code, comments, identifiers, docs, commit messages, PR titles and descriptions, issues, and CI output.
- The design lives in `docs/DESIGN.md`. Read it before changing behaviour, and keep it up to date.
- The CLI is the only interface for agents. Do not add an MCP server or any other wrapper.
- bmap only maps. Never add attacks, exploits, credential guessing, cracking, deauthentication, injection, pairing, or vulnerability checks.
- Built-in payloads and signatures are written from public specifications (RFCs, protocol documents), with the reference in each entry. Never copy, translate or derive from other scanners' databases (for example Nmap's `nmap-payloads` or `nmap-service-probes`, which are under the NPSL).
