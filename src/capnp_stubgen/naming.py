"""Mapping between schema file names and the python module names pycapnp's import hook uses."""

from __future__ import annotations

import keyword
import re


def module_name_for(schema_path: str) -> str:
    """``sub/my-file.capnp`` -> ``sub.my_file_capnp`` (what ``import sub.my_file_capnp`` resolves to)."""
    p = schema_path.replace("\\", "/").lstrip("/")
    if p.endswith(".capnp"):
        p = p[: -len(".capnp")]
    parts = [re.sub(r"[-\s]", "_", part) for part in p.split("/") if part and part != "."]
    if not parts:
        raise ValueError(f"cannot derive a module name from {schema_path!r}")
    parts[-1] += "_capnp"
    return ".".join(parts)


def stub_relpath(module: str) -> str:
    return module.replace(".", "/") + ".pyi"


def is_safe_identifier(name: str) -> bool:
    """True if ``name`` can be written as an attribute / parameter name in a stub."""
    return name.isidentifier() and not keyword.iskeyword(name)


def group_class_name(field_name: str) -> str:
    """Stub-only class name for the struct behind group ``opt``.

    pycapnp has no attribute for the group itself (``Point.Opt`` is the union's discriminant enum),
    so the stub class gets an underscore name that cannot be mistaken for a runtime attribute.
    """
    return f"_{field_name[:1].upper()}{field_name[1:]}_Group"


def group_attr_name(field_name: str) -> str:
    """The attribute pycapnp puts on the parent struct for group ``opt``: ``Opt``."""
    return field_name[:1].upper() + field_name[1:]
