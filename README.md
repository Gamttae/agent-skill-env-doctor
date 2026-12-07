# agent-skill-env-doctor

A portable agent skill for scanning code for environment variables,
generating a `.env.example`, and checking a `.env` file for missing
or extra keys. It finds what the code actually reads -- Python
`os.environ` and `os.getenv`, JS/TS `process.env`, shell `$VAR`,
Dockerfile `ENV` lines -- so onboarding, deploys, and
missing-variable crashes stop being guesswork. It works in Claude
Code, Codex, and Gemini CLI as a skill, and in ChatGPT or Gemini
chat as a pasted playbook.

The app crashes with `KeyError: 'API_KEY'` on the new machine. The
`.env.example` in the repo is six months old. Nobody knows which
variables the code actually reads. This skill answers that from the
code itself.

## Install

```bash
git clone https://github.com/Gamttae/agent-skill-env-doctor.git
```

Then copy the directory into your agent's skills folder (same `SKILL.md`
format works in all of them):

| Tool | Skills folder |
| --- | --- |
| Claude Code | `~/.claude/skills/env-doctor` |
| Codex | `~/.codex/skills/env-doctor` |
| Gemini CLI | `~/.gemini/skills/env-doctor` |
| ChatGPT / Gemini chat | paste `SKILL.md` into a Custom GPT's or Gem's instructions, or attach it and say "follow this skill" |

`SKILL.md` at the repo root is the skill; `scripts/` holds its tool.

## Use the script directly

No Claude needed — the script is plain Python 3.9+, zero dependencies.

```bash
python scripts/env_doctor.py scan .
python scripts/env_doctor.py scan . --format json
python scripts/env_doctor.py generate . --out .env.example
python scripts/env_doctor.py check . --env .env
```

`scan` prints the sorted variables the code reads (with `--format
json` it also prints their `file:line` locations). `generate`
writes a `.env.example` with one empty `NAME=` line per variable.
`check` reports **missing** keys (read by code, not in `.env`) and
**extra** keys (in `.env`, not read by code). Exit codes: `0` clean,
`2` missing or extra keys, `1` usage error.

## The rule this skill is built on

Commit `.env.example`. Never commit `.env`. And never put a real
secret in the example file — values are always empty.

## Development

Tests need pytest (`pip install pytest`); `python -m unittest` finds
0 tests because the suite is plain test functions, not unittest.TestCase classes.

```bash
python -m pytest          # 22 tests
```

## License

MIT
