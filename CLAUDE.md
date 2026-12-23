# bmap — notes for coding agents

- Everything in this repository is written in English: code, comments, identifiers, docs, commit messages, PR titles and descriptions, issues, and CI output.
- The design lives in `docs/DESIGN.md`. Read it before changing behaviour, and keep it up to date.
- The CLI is the only interface for agents. Do not add an MCP server or any other wrapper.
- bmap only maps. Never add attacks, exploits, credential guessing, cracking, deauthentication, injection, pairing, or vulnerability checks.
- Built-in payloads and signatures are written from public specifications (RFCs, protocol documents), with the reference in each entry. Never copy, translate or derive from other scanners' databases.
- Every change in behaviour comes with new or updated literal cases in `tests/cases/` in the same pull request. Never delete or loosen a case to make a change pass without explaining why. `scripts/check.py` is the fail-closed gate: it must pass.
- The code is written in [Blood](https://github.com/anomalyco/blood), pinned to 0.0.19 in `package.blood`. Before writing Blood, read its skill: `~/.blood/toolchains/v0.0.19/share/skill/SKILL.md` (installed with the compiler), and `blood guide <topic>`. Do not guess the syntax.
- Before pushing: `blood check && blood lint && blood test`, `python3 scripts/check.py`, then build with `blood build -o bmap-dev` and run `python3 scripts/run_cases.py ./bmap-dev` (on Linux, as root, `scripts/lab.sh python3 scripts/run_cases.py ./bmap-dev` also runs the lab cases).
- `src/generated.blood` comes from `schema/`, `data/` and `package.blood`. Edit those and run `python3 scripts/embed.py`.
- What a version cannot do is refused with `E_UNSUPPORTED`. Never accept a flag and ignore it, and never replace a technique by another one.
