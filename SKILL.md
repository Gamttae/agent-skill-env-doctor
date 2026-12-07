---
name: env-doctor
description: Scan code for environment variables, generate a .env.example, and check a .env file for missing or extra keys. Finds what the code actually reads -- Python os.environ and os.getenv, JS/TS process.env, shell $VAR, Dockerfile ENV lines -- so onboarding, deploys, and missing-variable crashes stop being guesswork. Works in Claude Code, Codex, and Gemini CLI as a skill, and in ChatGPT or Gemini chat as a pasted playbook. Use when onboarding a new developer, before a deploy, when the app crashes on a missing variable, or when .env.example is out of date.
---

# Env doctor

The app crashes with `KeyError: 'API_KEY'` on the new machine. The
`.env.example` in the repo is six months old. Nobody knows which
variables the code actually reads. This skill answers that from the
code itself: scan what the code reads, write the example file from
that list, and check the real `.env` against it.

## When to use it

- Onboarding a new developer -- give them a `.env.example` that
  matches the code.
- Before a deploy -- check the target environment has every key.
- When the app crashes on a missing variable.
- When `.env.example` is out of date and nobody trusts it.
- Before deleting a variable -- check whether the code still reads it.

## How it works

### 1. Scan

```bash
python scripts/env_doctor.py scan .
```

Prints the sorted list of variables the code reads. What it finds:

| Language | Patterns |
| --- | --- |
| Python | `os.environ["NAME"]`, `os.environ.get("NAME")`, `os.getenv("NAME")`, `environ.get("NAME")`, `os.environ.setdefault("NAME")` |
| JS / TS | `process.env.NAME`, `process.env["NAME"]`, `const { NAME } = process.env` |
| Shell | `$NAME`, `${NAME}` in `.sh` files |
| Dockerfile | `ENV NAME=value`, `ENV NAME value`, and `$NAME` in `RUN` lines |

Matches inside `#` and `//` comments are ignored. `node_modules`,
`.git`, `__pycache__`, `.venv`, `venv`, and `.env` files themselves
are skipped. `--format json` prints the variables with their
`file:line` locations.

### 2. Generate the example file

```bash
python scripts/env_doctor.py generate . --out .env.example
```

Writes a header comment plus one `NAME=` line per variable, sorted.
The values are always empty -- the example says which keys exist,
never what they are.

### 3. Check the real .env

```bash
python scripts/env_doctor.py check . --env .env
```

Reports two kinds of drift:

- **missing:** read by the code, not in `.env` -- the app will
  crash or misbehave without it.
- **extra:** in `.env`, not read by the code -- probably dead, safe
  to delete after checking.

Exit codes: `0` clean, `2` missing or extra keys, `1` usage error.
`--format json` prints `{"missing": [...], "extra": [...]}`.

### 4. Fill in the missing keys

Add the missing keys to `.env` with real values for this machine.
Then re-run the check until it is clean.

### 5. Commit the example, never the real file

Commit `.env.example`. Never commit `.env`.

## The five env questions

The scan catches what is read. These questions catch what is wrong.
Answer each in one line before a deploy:

1. **Which variables does the code actually read?** The scan list,
   not memory.
2. **Which have no default?** A missing key with no default is a
   crash waiting for a new machine.
3. **Which are secrets?** Keys, tokens, passwords -- they belong in
   the secret store, not in a chat log or a screenshot.
4. **Which are only for one environment?** Dev-only keys do not
   belong in the production `.env`.
5. **What breaks when one is missing?** Name the failure, not "it
   probably still works".

If any answer is "I don't know", find out before deploying.

## Rules

- Never commit a real `.env` file. Ever. The example file is the
  only one that belongs in the repo.
- Never put a real secret in `.env.example`. Values are always empty.
- A variable the code reads but `.env.example` lacks is a bug --
  fix the example, not the developer who tripped over it.
- Delete keys the code no longer reads. A stale key is a secret
  that outlived its purpose.
- The scan reads code, not config: a key that only exists in `.env`
  is extra until the code reads it.

## Scripts

- `scripts/env_doctor.py` -- stdlib-only scanner, generator, and
  checker. Subcommands `scan`, `generate`, `check`. `--format json`
  on `scan` and `check`. Exit `0`/`2`/`1`.

Runs on Python 3.9+ with no dependencies. Tests live in `tests/`
and use pytest.

## Using this skill outside Claude Code

The skill is plain Markdown plus one standalone script, so it works
anywhere:

- **Claude Code:** copy this directory to `~/.claude/skills/env-doctor/`
- **Codex:** copy it to `~/.codex/skills/env-doctor/`
- **Gemini CLI:** copy it to `~/.gemini/skills/env-doctor/`
- **ChatGPT / Gemini chat:** paste this file into a Custom GPT's or a
  Gem's instructions (or attach it and say "follow this skill"), then
  run the script in a terminal.
