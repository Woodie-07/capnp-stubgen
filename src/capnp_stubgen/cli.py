"""Command line interface: ``capnp-stubgen schema.capnp -I include/ -o typings``."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Sequence

from . import __version__
from .api import base_stub_files, generate_stubs, write_stubs
from .loader import SchemaLoadError

EPILOG = """\
Tell your type checker where the stubs are, e.g.

  pyright / Pylance   pyrightconfig.json:  {"stubPath": "typings", "reportMissingModuleSource": "none"}
  mypy                mypy.ini:            mypy_path = typings

("typings" is pyright's default stubPath.  reportMissingModuleSource is silenced because a
.capnp schema is not python source, which pyright would otherwise warn about on every import.)
"""


def main(argv: Sequence[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        prog="capnp-stubgen",
        description="Generate .pyi type stubs for pycapnp schemas, including RPC interfaces.",
        epilog=EPILOG,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    ap.add_argument("schemas", nargs="+", type=Path, metavar="SCHEMA.capnp", help="schema files to generate stubs for")
    ap.add_argument("-I", "--import-path", action="append", default=[], type=Path, metavar="DIR",
                    help="directory searched for imported schemas and used as the module root; repeatable. "
                         "Use the same directories you put on sys.path at runtime (default: each schema's own directory)")
    ap.add_argument("-o", "--out", default=Path("typings"), type=Path, metavar="DIR",
                    help="output directory (default: ./typings)")
    ap.add_argument("--no-base", action="store_true",
                    help="do not (re)write the stubs for pycapnp itself (capnp/ under the output directory)")
    ap.add_argument("--check", action="store_true",
                    help="write nothing; exit 1 if the stubs on disk are missing or out of date (for CI)")
    ap.add_argument("-q", "--quiet", action="store_true")
    ap.add_argument("--version", action="version", version=f"capnp-stubgen {__version__}")
    args = ap.parse_args(argv)

    missing = [p for p in args.schemas if not p.is_file()]
    if missing:
        print(f"capnp-stubgen: no such schema file: {', '.join(map(str, missing))}", file=sys.stderr)
        return 2
    roots = list(args.import_path) or sorted({p.resolve().parent for p in args.schemas})

    warnings: list[str] = []
    try:
        files = generate_stubs(args.schemas, roots, warnings=warnings)
    except SchemaLoadError as exc:
        print(f"capnp-stubgen: {exc}", file=sys.stderr)
        return 2
    if not args.no_base:
        files.update(base_stub_files())
    for w in warnings:
        print(f"capnp-stubgen: warning: {w}", file=sys.stderr)

    if args.check:
        stale = [rel for rel, text in sorted(files.items())
                 if not (args.out / rel).is_file() or (args.out / rel).read_text(encoding="utf-8") != text]
        for rel in stale:
            print(f"capnp-stubgen: out of date: {args.out / rel}", file=sys.stderr)
        return 1 if stale else 0

    written = write_stubs(files, args.out)
    if not args.quiet:
        schema_stubs = [r for r in files if not r.startswith("capnp/")]
        print(f"capnp-stubgen: {len(schema_stubs)} schema stub(s), {len(written)} file(s) written to {args.out}/")
        if written:
            print(f"Next: point your type checker at {args.out}/ (see capnp-stubgen --help).")
    return 0


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
