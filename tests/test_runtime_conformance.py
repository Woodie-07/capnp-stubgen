"""Every name a generated stub declares must exist at runtime, and vice versa.

The runtime side is dumped by ``runtime_shape.py`` in a subprocess (loading a schema aborts the whole
interpreter on a duplicate id, so it must not share a process with the generator).
"""
from __future__ import annotations

import ast
import json
import subprocess
import sys
from pathlib import Path

import pytest

from capnp_stubgen import generate_stubs
from capnp_stubgen.api import base_stub_files

HERE = Path(__file__).parent
SCHEMAS = HERE / "schemas"
FILES = ["calc.capnp", "uses.capnp", "edge.capnp", "consts.capnp", "unions.capnp", "optcfg.capnp"]
MODULES = ["calc_capnp", "uses_capnp", "edge_capnp", "consts_capnp", "unions_capnp", "optcfg_capnp", "sub.other_capnp"]


@pytest.fixture(scope="module")
def stubs() -> dict[str, ast.Module]:
    files = generate_stubs([SCHEMAS / f for f in FILES], [SCHEMAS])
    return {k[:-4].replace("/", "."): ast.parse(v) for k, v in files.items()}


@pytest.fixture(scope="module")
def runtime() -> dict:
    out = subprocess.run([sys.executable, str(HERE / "runtime_shape.py"), str(SCHEMAS), *MODULES],
                         capture_output=True, text=True, check=True)
    return json.loads(out.stdout)


def classes(node: ast.AST) -> dict[str, ast.ClassDef]:
    return {n.name: n for n in getattr(node, "body", []) if isinstance(n, ast.ClassDef)}


def members(cls: ast.ClassDef) -> set[str]:
    out: set[str] = set()
    for n in cls.body:
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)):
            out.add(n.name)
        elif isinstance(n, ast.AnnAssign) and isinstance(n.target, ast.Name):
            out.add(n.target.id)
        elif isinstance(n, ast.Assign):
            out.update(t.id for t in n.targets if isinstance(t, ast.Name))
        elif isinstance(n, ast.ClassDef):
            out.add(n.name)
    return out


def base_members(name: str) -> set[str]:
    tree = ast.parse(base_stub_files()["capnp/lib/capnp.pyi"])
    cls = classes(tree)[name]
    out = members(cls)
    for b in cls.bases:
        if isinstance(b, ast.Name) and b.id in classes(tree):
            out |= base_members(b.id)
    return out


def pub(names: set[str]) -> set[str]:
    return {n for n in names if not n.startswith("_")}


# Present on every runtime struct, but calling them is meaningless (``which`` raises on a struct without a
# union, ``init`` on one without list/struct fields), so the stubs declare them only where they make sense.
CONDITIONAL = {"which", "init", "init_resizable_list"}


def check_struct(stub: ast.ClassDef, shape: dict, where: str, problems: list[str]) -> None:
    declared = pub(members(stub)) - {"Pipeline"}
    runtime = set(shape["attrs"])
    if declared - runtime:
        problems.append(f"{where}: stub declares {sorted(declared - runtime)} but runtime lacks them")
    if runtime - declared:
        problems.append(f"{where}: runtime has {sorted(runtime - declared)} that the stub does not declare")

    for kind, rt_names, base in (("Reader", shape["reader"], "_DynamicStructReader"),
                                 ("Builder", shape["builder"], "_DynamicStructBuilder")):
        cls = classes(stub).get(kind)
        if cls is None:
            problems.append(f"{where}: no {kind} class")
            continue
        stub_names = pub(members(cls)) | pub(base_members(base))
        dynamic = "__getattr__" in members(cls)
        missing = (set(rt_names) - stub_names) - CONDITIONAL
        phantom = stub_names - set(rt_names)
        if missing and not dynamic:
            problems.append(f"{where}.{kind}: runtime has {sorted(missing)} missing from stub")
        if phantom:
            problems.append(f"{where}.{kind}: stub declares {sorted(phantom)} absent at runtime")


def test_structs_match_runtime(stubs, runtime):
    problems: list[str] = []
    for modname, shapes in runtime.items():
        tree = stubs[modname]
        for path, shape in shapes.items():
            if shape["kind"] != "struct":
                continue
            node: ast.AST = tree
            for part in path.split("."):
                node = classes(node).get(part)  # type: ignore[assignment]
                if node is None:
                    problems.append(f"{modname}: {path} not declared in stub")
                    break
            else:
                check_struct(node, shape, f"{modname}:{path}", problems)  # type: ignore[arg-type]
    assert not problems, "\n".join(problems)


def test_enums_and_interfaces_match_runtime(stubs, runtime):
    problems: list[str] = []
    for modname, shapes in runtime.items():
        tree = stubs[modname]
        for path, shape in shapes.items():
            if shape["kind"] not in ("enum", "interface"):
                continue
            node: ast.AST = tree
            for part in path.split("."):
                node = classes(node).get(part)  # type: ignore[assignment]
                if node is None:
                    problems.append(f"{modname}: {path} not declared in stub")
                    break
            else:
                declared = pub(members(node))  # type: ignore[arg-type]
                if shape["kind"] == "enum":
                    if declared != set(shape["attrs"]):
                        problems.append(f"{modname}:{path} enum {sorted(declared ^ set(shape['attrs']))}")
                else:
                    # runtime exposes Server, nested types, schema; Client / stub-only helpers are extra
                    rt = set(shape["attrs"])
                    stub_side = {d for d in declared if d != "Client"}
                    if stub_side != rt:
                        problems.append(f"{modname}:{path} interface attrs differ: {sorted(stub_side ^ rt)}")
    assert not problems, "\n".join(problems)


def test_interface_methods_match_runtime(stubs, runtime):
    """Client methods (own + inherited through base classes) and Server methods equal the schema's."""
    problems: list[str] = []
    for modname, shapes in runtime.items():
        tree = stubs[modname]
        for path, shape in shapes.items():
            if shape["kind"] != "interface":
                continue
            server = classes(classes(tree)[path.split(".")[0]])
            node: ast.AST = tree
            for part in path.split("."):
                node = classes(node)[part]
            srv = members(classes(node)["Server"])  # type: ignore[arg-type]
            declared_srv = {n for n in srv if not n.endswith("_context")}
            declared_ctx = {n[: -len("_context")] for n in srv if n.endswith("_context")}
            expect = set(shape["methods"])
            usable = {m for m in expect if m.isidentifier() and m not in __import__("keyword").kwlist}
            if declared_srv != usable:
                problems.append(f"{modname}:{path} Server methods {sorted(declared_srv ^ usable)}")
            if declared_ctx != expect:
                problems.append(f"{modname}:{path} Server *_context {sorted(declared_ctx ^ expect)}")
    assert not problems, "\n".join(problems)


# Set per instance (in ``__init__``) or only on the generated subclass, so ``hasattr(<class>, ...)`` is False.
INSTANCE_ATTRS = {
    ("_EnumModule", "schema"),
    ("_InterfaceModule", "schema"),
    ("_InterfaceModule", "Server"),
    ("_DynamicCapabilityServer", "schema"),  # set by the generated ``Interface.Server`` subclass
}


def test_base_stub_classes_match_runtime():
    """Public members of the hand-written core stubs agree with the compiled pycapnp classes."""
    import capnp
    from capnp.lib import capnp as L

    tree = ast.parse(base_stub_files()["capnp/lib/capnp.pyi"])
    problems = []
    skip_runtime_only = {"cast_as_dynamic"}
    for name, cls in classes(tree).items():
        if name in {"Type"}:
            continue
        rt = getattr(L, name, None) or getattr(capnp, name, None)
        if rt is None:
            if name not in {"_AsyncIoStream"}:
                problems.append(f"{name}: not found at runtime")
            continue
        for m in pub(members(cls)):
            if (name, m) in INSTANCE_ATTRS:
                continue
            if not hasattr(rt, m):
                problems.append(f"{name}.{m}: declared in stub, absent at runtime")
    assert not problems, "\n".join(problems)
