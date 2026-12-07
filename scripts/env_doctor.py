"""Scan code for environment variables, generate .env.example, check .env.

Reads the code, not the config: it finds the variables the code
actually reads -- Python os.environ / os.getenv, JS/TS process.env,
shell $VAR, and Dockerfile ENV lines -- then compares that list
against a .env file or writes it out as a .env.example.

Subcommands: scan, generate, check.
Exit codes: 0 = clean/success, 2 = check found missing or extra
keys, 1 = usage error.
"""

from __future__ import annotations

import argparse
import json
import pathlib
import re
import sys

IGNORED_DIRS = {".git", "__pycache__", ".venv", "venv", "node_modules"}
IGNORED_FILES = {".env", ".env.example", ".env.local", ".env.production"}

NAME = r"[A-Za-z_][A-Za-z0-9_]*"
UPPER_NAME = r"[A-Z][A-Z0-9_]*"

PYTHON_PATTERNS = (
    re.compile(r"os\.environ\s*\[\s*[\"'](" + NAME + r")[\"']\s*\]"),
    re.compile(r"(?:os\.environ|environ)\.(?:get|setdefault)\s*\(\s*[\"'](" + NAME + r")[\"']"),
    re.compile(r"os\.getenv\s*\(\s*[\"'](" + NAME + r")[\"']"),
)

JS_PATTERNS = (
    re.compile(r"process\.env\.(" + NAME + r")"),
    re.compile(r"process\.env\s*\[\s*[\"'](" + NAME + r")[\"']\s*\]"),
)
JS_DESTRUCTURE_RE = re.compile(r"\{\s*([^}]*)\}\s*=\s*process\.env\b")

SHELL_PATTERNS = (
    re.compile(r"\$\{(" + UPPER_NAME + r")"),
    re.compile(r"\$(" + UPPER_NAME + r")"),
)

DOCKER_ENV_RE = re.compile(r"^\s*ENV\s+(.+)$")


def strip_comment(line: str, markers: tuple[str, ...]) -> str:
    """Cut a trailing comment, keeping # or // inside string literals."""
    quote: str | None = None
    i = 0
    while i < len(line):
        char = line[i]
        if quote is not None:
            if char == quote and line[i - 1] != "\\":
                quote = None
        elif char in ("'", '"'):
            quote = char
        else:
            for marker in markers:
                if line.startswith(marker, i):
                    return line[:i]
        i += 1
    return line


def _names_from(line: str, patterns: tuple[re.Pattern, ...]) -> list[str]:
    found: list[str] = []
    for pattern in patterns:
        found.extend(pattern.findall(line))
    return found


def _js_destructure(line: str) -> list[str]:
    match = JS_DESTRUCTURE_RE.search(line)
    if not match:
        return []
    names: list[str] = []
    for part in match.group(1).split(","):
        part = part.strip()
        if not part:
            continue
        name = re.split(r"[:=]", part, maxsplit=1)[0].strip()
        if re.fullmatch(NAME, name):
            names.append(name)
    return names


def _join_continuations(lines: list[str]) -> list[str]:
    joined: list[str] = []
    buf = ""
    for line in lines:
        if line.rstrip().endswith("\\"):
            buf += line.rstrip()[:-1] + " "
        else:
            joined.append(buf + line)
            buf = ""
    if buf:
        joined.append(buf)
    return joined


def _docker_env(line: str) -> list[str]:
    match = DOCKER_ENV_RE.match(line)
    if not match:
        return []
    rest = match.group(1).strip()
    tokens = rest.split()
    if not tokens:
        return []
    if "=" in tokens[0]:
        return [t.split("=", 1)[0] for t in tokens if re.fullmatch(NAME, t.split("=", 1)[0])]
    return [tokens[0]] if re.fullmatch(NAME, tokens[0]) else []


def scan_dir(root: pathlib.Path) -> dict[str, list[str]]:
    """Map each variable name to the sorted file:line locations that read it."""
    locations: dict[str, list[str]] = {}
    for path in sorted(root.rglob("*")):
        if not path.is_file():
            continue
        if any(part in IGNORED_DIRS for part in path.parts):
            continue
        if path.name in IGNORED_FILES:
            continue
        for number, name in _scan_with_lines(path):
            locations.setdefault(name, []).append(f"{path.relative_to(root)}:{number}")
    return {name: sorted(set(locs)) for name, locs in sorted(locations.items())}


def _scan_with_lines(path: pathlib.Path) -> list[tuple[int, str]]:
    """(line number, variable name) pairs in file order."""
    name = path.name
    suffix = path.suffix.lower()
    if suffix == ".py":
        patterns, markers, extra = PYTHON_PATTERNS, ("#",), None
    elif suffix in {".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs"}:
        patterns, markers, extra = JS_PATTERNS, ("//",), _js_destructure
    elif suffix in {".sh", ".bash", ".zsh"}:
        patterns, markers, extra = SHELL_PATTERNS, ("#",), None
    elif name == "Dockerfile" or name.startswith("Dockerfile."):
        patterns, markers, extra = SHELL_PATTERNS, ("#",), None
    else:
        return []
    try:
        text = path.read_text(errors="ignore")
    except OSError:
        return []
    found: list[tuple[int, str]] = []
    for number, line in enumerate(_join_continuations(text.splitlines()), start=1):
        code = strip_comment(line, markers)
        for var in _names_from(code, patterns):
            found.append((number, var))
        if extra is not None:
            for var in extra(code):
                found.append((number, var))
        if name == "Dockerfile" or name.startswith("Dockerfile."):
            for var in _docker_env(code):
                found.append((number, var))
    return found


def parse_env_file(path: pathlib.Path) -> list[str]:
    """Keys of a .env file, in order, ignoring comments and blanks."""
    keys: list[str] = []
    for raw in path.read_text(errors="ignore").splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("export "):
            line = line[len("export ") :].strip()
        if "=" not in line:
            continue
        key = line.split("=", 1)[0].strip()
        if re.fullmatch(NAME, key) and key not in keys:
            keys.append(key)
    return keys


def render_example(variables: list[str]) -> str:
    lines = [
        "# Generated by env-doctor. Fill in real values.",
        "# Never commit a real .env file or a real secret here.",
    ]
    lines.extend(f"{name}=" for name in sorted(variables))
    return "\n".join(lines) + "\n"


def _require_dir(path: pathlib.Path) -> int | None:
    if not path.is_dir():
        print(f"env-doctor: not a directory: {path}", file=sys.stderr)
        return 1
    return None


def cmd_scan(args: argparse.Namespace) -> int:
    root = pathlib.Path(args.dir)
    if (err := _require_dir(root)) is not None:
        return err
    result = scan_dir(root)
    if args.format == "json":
        print(json.dumps({"variables": sorted(result), "locations": result}, indent=2))
    else:
        for name in sorted(result):
            print(name)
    return 0


def cmd_generate(args: argparse.Namespace) -> int:
    root = pathlib.Path(args.dir)
    if (err := _require_dir(root)) is not None:
        return err
    out = pathlib.Path(args.out)
    variables = sorted(scan_dir(root))
    out.write_text(render_example(variables))
    print(f"wrote {out} ({len(variables)} variable(s))")
    return 0


def cmd_check(args: argparse.Namespace) -> int:
    root = pathlib.Path(args.dir)
    if (err := _require_dir(root)) is not None:
        return err
    env_path = pathlib.Path(args.env)
    if not env_path.is_file():
        print(f"env-doctor: not a file: {args.env}", file=sys.stderr)
        return 1
    scanned = set(scan_dir(root))
    present = set(parse_env_file(env_path))
    missing = sorted(scanned - present)
    extra = sorted(present - scanned)
    if args.format == "json":
        print(json.dumps({"missing": missing, "extra": extra}, indent=2))
    else:
        for name in missing:
            print(f"missing: {name} (read by code, not in {args.env})")
        for name in extra:
            print(f"extra: {name} (in {args.env}, not read by code)")
        if not missing and not extra:
            print(".env matches the code.")
    return 2 if missing or extra else 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="env-doctor",
        description="Scan code for env vars, generate .env.example, check .env.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    scan = sub.add_parser("scan", help="list the env vars the code reads")
    scan.add_argument("dir", help="directory to scan")
    scan.add_argument("--format", choices=["text", "json"], default="text")
    scan.set_defaults(func=cmd_scan)

    gen = sub.add_parser("generate", help="write a .env.example from the scan")
    gen.add_argument("dir", help="directory to scan")
    gen.add_argument("--out", default=".env.example", help="output file")
    gen.set_defaults(func=cmd_generate)

    check = sub.add_parser("check", help="compare the scan against a .env file")
    check.add_argument("dir", help="directory to scan")
    check.add_argument("--env", required=True, help="path to the .env file")
    check.add_argument("--format", choices=["text", "json"], default="text")
    check.set_defaults(func=cmd_check)

    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
