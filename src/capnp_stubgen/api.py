"""Public Python API."""

from __future__ import annotations

from importlib import resources
from pathlib import Path
from typing import Iterable

from .emit import emit_module
from .loader import Loader
from .naming import stub_relpath


def generate_stubs(
    files: Iterable[Path | str], import_paths: Iterable[Path | str] = (), *, warnings: list[str] | None = None
) -> dict[str, str]:
    """Return ``{relative .pyi path: source}`` for the given schemas and every schema they depend on."""
    loader = Loader(Path(p) for p in import_paths)
    loader.load(Path(f) for f in files)
    if warnings is not None:
        warnings.extend(loader.warnings)
    return {stub_relpath(mod.name): emit_module(mod) for mod in loader.modules.values()}


def base_stub_files() -> dict[str, str]:
    """Stubs for pycapnp's own API (``capnp``), as ``{relative path: source}``."""
    root = resources.files("capnp_stubgen").joinpath("base_stubs")
    out: dict[str, str] = {}

    def walk(node, prefix: str) -> None:  # type: ignore[no-untyped-def]
        for child in node.iterdir():
            if child.is_dir():
                walk(child, f"{prefix}{child.name}/")
            elif child.name.endswith(".pyi"):
                out[f"{prefix}{child.name}"] = child.read_text(encoding="utf-8")

    walk(root, "")
    return out


def write_stubs(files: dict[str, str], out_dir: Path | str) -> list[Path]:
    written = []
    for rel, text in files.items():
        dest = Path(out_dir) / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        if not dest.exists() or dest.read_text(encoding="utf-8") != text:
            dest.write_text(text, encoding="utf-8")
            written.append(dest)
    return written
