"""Tests for env-doctor: scanning, generating, checking."""

import json
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

from env_doctor import main, parse_env_file, render_example, scan_dir  # noqa: E402

SCRIPTS = Path(__file__).resolve().parent.parent / "scripts"


def write(tmp_path, rel, content):
    path = tmp_path / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content)
    return path


def run(*args):
    return subprocess.run(
        [sys.executable, str(SCRIPTS / "env_doctor.py"), *args],
        capture_output=True,
        text=True,
    )


def test_python_os_environ_bracket(tmp_path):
    write(tmp_path, "app.py", 'import os\n\nkey = os.environ["API_KEY"]\n')
    assert "API_KEY" in scan_dir(tmp_path)


def test_python_getenv_and_environ_get(tmp_path):
    write(
        tmp_path,
        "app.py",
        'import os\n\na = os.getenv("DEBUG")\nb = os.environ.get("PORT", "8000")\n',
    )
    result = scan_dir(tmp_path)
    assert "DEBUG" in result
    assert "PORT" in result


def test_python_comment_ignored(tmp_path):
    write(tmp_path, "app.py", '# os.environ["SECRET"]\nkey = os.environ["REAL"]\n')
    result = scan_dir(tmp_path)
    assert "SECRET" not in result
    assert "REAL" in result


def test_python_comment_after_code_ignored(tmp_path):
    write(tmp_path, "app.py", 'a = os.getenv("A")  # os.getenv("B")\n')
    result = scan_dir(tmp_path)
    assert "A" in result
    assert "B" not in result


def test_js_process_env(tmp_path):
    write(tmp_path, "app.js", 'const key = process.env.API_KEY;\nconst p = process.env["PORT"];\n')
    result = scan_dir(tmp_path)
    assert "API_KEY" in result
    assert "PORT" in result


def test_js_destructuring(tmp_path):
    write(tmp_path, "app.js", 'const { API_KEY, PORT = 3000 } = process.env;\n')
    result = scan_dir(tmp_path)
    assert "API_KEY" in result
    assert "PORT" in result


def test_js_comment_ignored(tmp_path):
    write(tmp_path, "app.js", '// process.env.SECRET\nconst a = process.env.REAL;\n')
    result = scan_dir(tmp_path)
    assert "SECRET" not in result
    assert "REAL" in result


def test_shell_dollar_vars(tmp_path):
    write(tmp_path, "run.sh", 'echo $API_URL\necho ${TIMEOUT}\n')
    result = scan_dir(tmp_path)
    assert "API_URL" in result
    assert "TIMEOUT" in result


def test_dockerfile_env(tmp_path):
    write(tmp_path, "Dockerfile", "FROM python:3.12\nENV APP_ENV=prod DEBUG=1\nRUN echo $APP_ENV\n")
    result = scan_dir(tmp_path)
    assert "APP_ENV" in result
    assert "DEBUG" in result


def test_dockerfile_env_single_pair(tmp_path):
    write(tmp_path, "Dockerfile", "FROM node:20\nENV NODE_ENV production\n")
    assert "NODE_ENV" in scan_dir(tmp_path)


def test_ignored_directories_skipped(tmp_path):
    write(tmp_path, "node_modules/pkg/index.js", "const a = process.env.HIDDEN;\n")
    write(tmp_path, ".venv/lib/x.py", 'import os\nos.getenv("ALSO_HIDDEN")\n')
    write(tmp_path, "src/app.py", 'import os\nos.getenv("VISIBLE")\n')
    result = scan_dir(tmp_path)
    assert "VISIBLE" in result
    assert "HIDDEN" not in result
    assert "ALSO_HIDDEN" not in result


def test_env_files_not_scanned(tmp_path):
    write(tmp_path, ".env", "SECRET_IN_ENV=abc\n")
    write(tmp_path, "app.py", 'import os\nos.getenv("REAL")\n')
    result = scan_dir(tmp_path)
    assert "SECRET_IN_ENV" not in result
    assert "REAL" in result


def test_scan_sorts_and_reports_locations(tmp_path):
    write(tmp_path, "a.py", 'import os\nos.getenv("ZEBRA")\nos.getenv("ALPHA")\n')
    result = scan_dir(tmp_path)
    assert list(result) == ["ALPHA", "ZEBRA"]
    assert result["ZEBRA"] == ["a.py:2"]


def test_generate_writes_example(tmp_path):
    write(tmp_path, "app.py", 'import os\nos.getenv("API_KEY")\nos.getenv("PORT")\n')
    out = tmp_path / ".env.example"
    assert run("generate", str(tmp_path), "--out", str(out)).returncode == 0
    text = out.read_text()
    assert "API_KEY=" in text
    assert "PORT=" in text
    assert "Never commit" in text
    assert text.index("API_KEY=") < text.index("PORT=")


def test_render_example_sorted():
    assert render_example(["B", "A"]).splitlines()[2:] == ["A=", "B="]


def test_check_clean(tmp_path):
    write(tmp_path, "app.py", 'import os\nos.getenv("API_KEY")\n')
    env = write(tmp_path, ".env", "API_KEY=abc\n")
    result = run("check", str(tmp_path), "--env", str(env))
    assert result.returncode == 0
    assert ".env matches the code." in result.stdout


def test_check_missing_and_extra(tmp_path):
    write(tmp_path, "app.py", 'import os\nos.getenv("API_KEY")\nos.getenv("PORT")\n')
    env = write(tmp_path, ".env", "API_KEY=abc\nOLD_KEY=x\n")
    result = run("check", str(tmp_path), "--env", str(env))
    assert result.returncode == 2
    assert "missing: PORT" in result.stdout
    assert "extra: OLD_KEY" in result.stdout


def test_check_json_output(tmp_path):
    write(tmp_path, "app.py", 'import os\nos.getenv("API_KEY")\n')
    env = write(tmp_path, ".env", "OTHER=x\n")
    result = run("check", str(tmp_path), "--env", str(env), "--format", "json")
    data = json.loads(result.stdout)
    assert data == {"missing": ["API_KEY"], "extra": ["OTHER"]}
    assert result.returncode == 2


def test_parse_env_file_handles_export_and_comments(tmp_path):
    env = write(tmp_path, ".env", "# comment\nexport API_KEY=abc\nPORT=8000\n\nEMPTY=\n")
    assert parse_env_file(env) == ["API_KEY", "PORT", "EMPTY"]


def test_scan_json_output(tmp_path):
    write(tmp_path, "app.js", "const a = process.env.API_KEY;\n")
    result = run("scan", str(tmp_path), "--format", "json")
    data = json.loads(result.stdout)
    assert data["variables"] == ["API_KEY"]
    assert data["locations"]["API_KEY"] == ["app.js:1"]


def test_missing_dir_exits_one(tmp_path):
    assert run("scan", str(tmp_path / "nope")).returncode == 1
    assert run("generate", str(tmp_path / "nope")).returncode == 1
    assert run("check", str(tmp_path / "nope"), "--env", str(tmp_path / ".env")).returncode == 1


def test_empty_dir_scans_clean(tmp_path):
    result = run("scan", str(tmp_path))
    assert result.returncode == 0
    assert result.stdout == ""
