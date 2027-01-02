# Notes for coding agents

@README.md

The README above says what bmap is, what works and how to build it. This file only adds the rules for changing it.

- Everything in this repository is written in English: code, comments, identifiers, docs, commit messages, PR titles and descriptions, issues, and CI output.
- The name is always written `bmap`, in lower case, also in prose and at the start of a sentence, like the other Blood tools.
- The design lives in `docs/DESIGN.md`. Read it before changing behaviour, and keep it up to date.
- bmap maps IP networks only, from ARP to the application layer. Do not add Wi-Fi or Bluetooth: section 6.6 of the design says what is out of scope and why.
- Do not add an MCP server or any other wrapper around the CLI.
- Never add attacks, exploits, credential guessing, cracking, deauthentication, injection, pairing, or vulnerability checks.
- bmap has no intrusive mode, and it will not have one. Never add an `--intrusive` flag, the idle (zombie) scan, extension or path enumeration, DNS zone transfers, or TLS cipher suite enumeration. Other tools do that; section 6.6 of the design lists them.
- Built-in payloads and signatures are written from public specifications (RFCs, protocol documents), with the reference in each entry. Never copy, translate or derive from other scanners' databases.
- Every change in behaviour comes with new or updated literal cases in `tests/cases/` in the same pull request. Never delete or loosen a case to make a change pass without explaining why.
- What a version cannot do is refused with `E_UNSUPPORTED`. Never accept a flag and ignore it, and never replace a technique by another one.
- Before writing Blood, read its skill: `~/.blood/toolchains/v0.0.30/share/skill/SKILL.md` (installed with the compiler), and `blood guide <topic>`. Do not guess the syntax. The compiler version is pinned in `package.blood`.
- `src/generated.blood` comes from `schema/`, `data/` and `package.blood`. Edit those and run `make embed`.
- The gate, the test runner and the generator are in `tools/`, a package of its own, because bmap may not touch files. Its JSON Schema validator knows only the keywords that our schemas use and refuses the rest: to use a new one, add it there with its tests.
- Before every push, run `scripts/verify.sh` and push only if it ends with `verified`. It checks, lints and tests the code, runs the gate (`bmap-tools check`), builds, and runs the literal cases, without Docker: it skips the ones that need the test lab.
- When a change touches scanning, banners or payloads, also run `make up && make test-integration` (needs Docker; on Linux it runs the test lab too) before the push. If you change an image version in `compose.yaml`, update its case in `tests/integration/` in the same pull request.
- Agents only create tags, and only when asked. Never create, edit or publish a GitHub release, by hand or from a workflow: the maintainer does it.
- Do not add a `CLAUDE.md` or `CLAUDE.local.md`: Claude Code would read it instead of this file.
