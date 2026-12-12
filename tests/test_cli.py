from __future__ import annotations

from pathlib import Path

from capnp_stubgen.cli import main

SCHEMAS = Path(__file__).parent / "schemas"


def run(*args: str) -> int:
    return main([*args])


def test_writes_schema_and_base_stubs(tmp_path: Path) -> None:
    out = tmp_path / "typings"
    assert run(str(SCHEMAS / "uses.capnp"), "-I", str(SCHEMAS), "-o", str(out), "-q") == 0
    assert (out / "uses_capnp.pyi").is_file()
    assert (out / "sub" / "other_capnp.pyi").is_file()  # dependency picked up automatically
    assert (out / "capnp" / "lib" / "capnp.pyi").is_file()


def test_no_base(tmp_path: Path) -> None:
    out = tmp_path / "typings"
    assert run(str(SCHEMAS / "calc.capnp"), "-I", str(SCHEMAS), "-o", str(out), "--no-base", "-q") == 0
    assert not (out / "capnp").exists()


def test_check_detects_stale_and_missing(tmp_path: Path) -> None:
    out = tmp_path / "typings"
    args = [str(SCHEMAS / "calc.capnp"), "-I", str(SCHEMAS), "-o", str(out), "-q"]
    assert run(*args, "--check") == 1  # nothing written yet
    assert run(*args) == 0
    assert run(*args, "--check") == 0
    (out / "calc_capnp.pyi").write_text("# edited\n")
    assert run(*args, "--check") == 1


def test_missing_file_and_broken_schema(tmp_path: Path, capsys) -> None:
    assert run(str(tmp_path / "nope.capnp")) == 2
    bad = tmp_path / "bad.capnp"
    bad.write_text("@0xa1b2c3d4e5f6a1a1;\nstruct Broken { x @0 :Nope; }\n")
    assert run(str(bad), "-o", str(tmp_path / "o")) == 2  # an abort inside libcapnp must not kill us
    assert "Not defined: Nope" in capsys.readouterr().err


def test_output_is_deterministic(tmp_path: Path) -> None:
    a, b = tmp_path / "a", tmp_path / "b"
    for d in (a, b):
        assert run(str(SCHEMAS / "calc.capnp"), "-I", str(SCHEMAS), "-o", str(d), "-q") == 0
    assert (a / "calc_capnp.pyi").read_text() == (b / "calc_capnp.pyi").read_text()
