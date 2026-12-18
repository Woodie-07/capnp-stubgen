"""Type-check usage files against freshly generated stubs with pyright and mypy, and run the valid one."""
from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from capnp_stubgen import generate_stubs
from capnp_stubgen.api import base_stub_files, write_stubs

HERE = Path(__file__).parent
SCHEMAS = HERE / "schemas"
USAGE = HERE / "typing"
FILES = ["calc.capnp", "uses.capnp", "edge.capnp", "unions.capnp", "optcfg.capnp"]


@pytest.fixture(scope="module")
def project(tmp_path_factory: pytest.TempPathFactory) -> Path:
    root = tmp_path_factory.mktemp("proj")
    stubs = generate_stubs([SCHEMAS / f for f in FILES], [SCHEMAS])
    write_stubs(stubs, root / "typings")
    write_stubs(base_stub_files(), root / "typings")
    for f in USAGE.glob("usage_*.py"):
        shutil.copy(f, root / f.name)
    (root / "pyrightconfig.json").write_text(json.dumps(
        {"stubPath": "typings", "pythonVersion": "3.12", "reportMissingModuleSource": "none"}))
    (root / "mypy.ini").write_text("[mypy]\nmypy_path = typings\npython_version = 3.12\n")
    return root


def expected_error_lines(path: Path) -> set[int]:
    return {i + 1 for i, line in enumerate(path.read_text().splitlines()) if re.search(r"# E\d+", line)}


def pyright(project: Path, *files: str) -> list[dict]:
    if not shutil.which("pyright"):
        pytest.skip("pyright not installed")
    out = subprocess.run(["pyright", "--outputjson", *files], cwd=project, capture_output=True, text=True)
    return json.loads(out.stdout)["generalDiagnostics"]


def mypy(project: Path, *files: str) -> str:
    if not shutil.which("mypy"):
        pytest.skip("mypy not installed")
    out = subprocess.run(["mypy", "--config-file", "mypy.ini", "--no-error-summary", *files], cwd=project,
                         capture_output=True, text=True)
    return out.stdout


@pytest.mark.parametrize("name", ["usage_ok.py", "usage_edge.py"])
def test_pyright_accepts_valid_usage(project: Path, name: str) -> None:
    errors = [d for d in pyright(project, name) if d["severity"] == "error"]
    assert not errors, "\n".join(f"{d['range']['start']['line'] + 1}: {d['message']}" for d in errors)


@pytest.mark.parametrize("name", ["usage_ok.py", "usage_edge.py"])
def test_mypy_accepts_valid_usage(project: Path, name: str) -> None:
    errors = [line for line in mypy(project, name).splitlines() if ": error:" in line]
    assert not errors, "\n".join(errors)


def test_pyright_rejects_every_marked_mistake(project: Path) -> None:
    flagged = {d["range"]["start"]["line"] + 1 for d in pyright(project, "usage_bad.py") if d["severity"] == "error"}
    expected = expected_error_lines(USAGE / "usage_bad.py")
    assert expected <= flagged, f"not rejected: lines {sorted(expected - flagged)}"
    assert flagged <= expected, f"unexpected errors on lines {sorted(flagged - expected)}"


def test_mypy_rejects_every_marked_mistake(project: Path) -> None:
    flagged = {int(m.group(1)) for m in re.finditer(r"usage_bad\.py:(\d+): error", mypy(project, "usage_bad.py"))}
    expected = expected_error_lines(USAGE / "usage_bad.py")
    assert expected <= flagged, f"not rejected: lines {sorted(expected - flagged)}"


def test_valid_usage_really_runs() -> None:
    """The code the stubs bless must work against the real library, not just type-check."""
    import os

    out = subprocess.run([sys.executable, str(USAGE / "usage_ok.py")], capture_output=True, text=True,
                         env={**os.environ, "PYTHONPATH": str(SCHEMAS), "PYTHONWARNINGS": "ignore"})
    assert out.returncode == 0, out.stderr[-2000:]
    assert "all runtime checks passed" in out.stdout
