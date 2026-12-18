"""Front end: read ``.capnp`` files with pycapnp's own ``SchemaParser`` and build the IR.

Using the same parser the runtime uses guarantees the stubs agree with what
``import foo_capnp`` will really produce, and needs nothing beyond ``pycapnp``
(no ``capnp`` compiler binary).
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path
from typing import Any, Iterable

from . import model as m
from .naming import group_attr_name, group_class_name, module_name_for

NO_DISCRIMINANT = 0xFFFF

_PRIMS = {
    "void": "void",
    "bool": "bool",
    "int8": "int",
    "int16": "int",
    "int32": "int",
    "int64": "int",
    "uint8": "int",
    "uint16": "int",
    "uint32": "int",
    "uint64": "int",
    "float32": "float",
    "float64": "float",
    "text": "text",
    "data": "data",
    "anyPointer": "any",
}


class SchemaLoadError(Exception):
    pass


# libcapnp reports some schema errors (syntax errors, undefined names, duplicate ids) by calling
# std::terminate, which kills the whole interpreter instead of raising KjException.  Parsing a file in a
# child process first turns such an abort into an ordinary, readable error.
_PREFLIGHT = """
import sys, capnp
disk, rel, *roots = sys.argv[1:]
capnp.SchemaParser().load(disk, display_name=rel, imports=roots)
"""


def _explain_abort(stderr: str) -> str:
    lines = [ln.strip() for ln in stderr.splitlines() if ln.strip()]
    useful = [ln for ln in lines if "failed:" in ln or "what()" in ln or ln.startswith("Traceback") is False and "Error" in ln]
    msg = [ln.replace("what():", "").strip() for ln in (useful or lines[:3])]
    return "; ".join(dict.fromkeys(msg))


class Loader:
    def __init__(self, import_paths: Iterable[Path] = ()) -> None:
        try:
            import capnp  # noqa: F401  (imported lazily so the emitter can be used without pycapnp)
        except ImportError as exc:  # pragma: no cover
            raise SchemaLoadError("pycapnp is required to read schemas: pip install pycapnp") from exc
        import capnp as _capnp

        self._capnp = _capnp
        self.roots: list[Path] = [Path(p).resolve() for p in import_paths]
        self.parser = _capnp.SchemaParser()
        self.modules: dict[str, m.Module] = {}
        self.warnings: list[str] = []
        self._pending: dict[str, str] = {}  # schema rel path -> module name, for dependency files
        self._cur: m.Module | None = None
        self._cur_rel = ""

    # ------------------------------------------------------------------ files

    def load(self, paths: Iterable[Path]) -> list[m.Module]:
        """Load the given schema files, then every file whose types they reference."""
        requested: list[m.Module] = []
        for p in paths:
            requested.append(self._load_file(Path(p).resolve(), self._rel_for(Path(p).resolve())))
        while self._pending:
            rel, name = self._pending.popitem()
            if name in self.modules:
                continue
            disk = self._find(rel)
            if disk is None:
                self.warnings.append(
                    f"cannot find imported schema {rel!r} in the import paths; "
                    f"references to its types will resolve to Any (add -I <dir>)"
                )
                continue
            self._load_file(disk, rel)
        return requested

    def _rel_for(self, path: Path) -> str:
        for root in self.roots:
            try:
                return path.relative_to(root).as_posix()
            except ValueError:
                continue
        # Not below any import root: make its directory a root, like running pycapnp from there.
        self.roots.insert(0, path.parent)
        return path.name

    def _find(self, rel: str) -> Path | None:
        for root in self.roots:
            cand = root / rel.lstrip("/")
            if cand.is_file():
                return cand
        return None

    def _load_file(self, disk: Path, rel: str) -> m.Module:
        name = module_name_for(rel)
        if name in self.modules:
            return self.modules[name]
        self._preflight(disk, rel)
        try:
            pymod = self.parser.load(str(disk), display_name=rel, imports=[str(r) for r in self.roots])
        except self._capnp.KjException as exc:
            raise SchemaLoadError(f"{disk}: {exc}") from exc
        module = m.Module(name=name, source=rel)
        self.modules[name] = module
        prev = (self._cur, self._cur_rel)
        self._cur, self._cur_rel = module, rel
        try:
            file_schema = pymod._nodeSchema
            for nested in pymod._nodeProto.nestedNodes:
                decl = self._decl(nested.name, file_schema.get_nested(nested.name), pymod, (nested.name,))
                if decl is not None:
                    module.decls.append(decl)
        finally:
            self._cur, self._cur_rel = prev
        return module

    def _preflight(self, disk: Path, rel: str) -> None:
        proc = subprocess.run(
            [sys.executable, "-c", _PREFLIGHT, str(disk), rel, *[str(r) for r in self.roots]],
            capture_output=True, text=True,
        )
        if proc.returncode != 0:
            raise SchemaLoadError(f"{disk}: {_explain_abort(proc.stderr) or 'schema could not be parsed'}")

    # ------------------------------------------------------------ declarations

    def _decl(self, name: str, parsed: Any, parent_obj: Any, path: tuple[str, ...]) -> m.Decl | None:
        kind = parsed.node.which()
        if kind == "const":
            return m.Const(name, self._const_type(parsed, getattr(parent_obj, name, None)))
        obj = getattr(parent_obj, name, None)
        if kind == "struct":
            return self._struct(obj.schema, name, path, obj)
        if kind == "enum":
            return m.Enum(name, path, [e for e, _ in sorted(obj.schema.enumerants.items(), key=lambda kv: kv[1])])
        if kind == "interface":
            return self._interface(obj.schema, name, path, obj)
        return None  # annotations

    def _const_type(self, parsed: Any, value: Any) -> m.TypeRef:
        t = parsed.node.const.type
        which = t.which()
        if which in _PRIMS:
            return m.Prim(_PRIMS[which])
        schema = getattr(value, "schema", None)
        if which == "struct" and schema is not None:
            return self._named("struct", schema)
        return m.Prim("any")  # list / enum / interface constants: rare, left untyped

    def _nested(self, schema: Any, obj: Any, path: tuple[str, ...]) -> list[m.Decl]:
        out: list[m.Decl] = []
        for n in schema.node.nestedNodes:
            child = getattr(obj, n.name, None)
            if child is None or not hasattr(child, "schema"):
                continue  # e.g. constants nested in a type are not reachable through pycapnp
            kind = child.schema.node.which()
            cpath = path + (n.name,)
            if kind == "struct":
                out.append(self._struct(child.schema, n.name, cpath, child))
            elif kind == "enum":
                out.append(
                    m.Enum(n.name, cpath, [e for e, _ in sorted(child.schema.enumerants.items(), key=lambda kv: kv[1])])
                )
            elif kind == "interface":
                out.append(self._interface(child.schema, n.name, cpath, child))
        return out

    # ------------------------------------------------------------------ structs

    def _struct(
        self, schema: Any, name: str, path: tuple[str, ...], obj: Any = None, *, is_group: bool = False,
        is_results: bool = False, stub_only: bool = False,
    ) -> m.Struct:
        struct = m.Struct(name=name, path=path, is_group=is_group, is_results=is_results,
                          stub_only=stub_only or is_group)
        struct.has_union = schema.node.struct.discriminantCount > 0
        struct.fields, groups = self._fields(schema, path, parent_is_runtime_module=not struct.stub_only)
        struct.nested = list(groups)
        struct.groups = self._group_attrs(schema)
        if schema.union_fields and not schema.non_union_fields:
            # pycapnp: ``Union`` enum with capitalised member names (see _StructModule.__init__)
            struct.union_enum = [
                (f.name[:1].upper() + f.name[1:], f.discriminantValue) for f in schema.node.struct.fields
            ]
            if not struct.stub_only:
                struct.which_enum_path, struct.which_enum_capitalised = path + ("Union",), True
        if obj is not None:
            struct.nested += self._nested(schema, obj, path)
        return struct

    def _group_attrs(self, schema: Any) -> list[m.GroupAttr]:
        attrs: list[m.GroupAttr] = []
        for field, raw in zip(schema.node.struct.fields, schema.fields_list):
            if field.which() != "group":
                continue
            name = field.name[:1].upper() + field.name[1:]
            gnode = raw.schema.node.struct
            if gnode.discriminantCount == 0:
                attrs.append(m.GroupAttr(name))
            else:
                attrs.append(m.GroupAttr(name, [(f.name, f.discriminantValue) for f in gnode.fields]))
        return attrs

    def _fields(
        self, schema: Any, path: tuple[str, ...], parent_is_runtime_module: bool = False
    ) -> tuple[list[m.Field], list[m.Struct]]:
        fields: list[m.Field] = []
        groups: list[m.Struct] = []
        for f in schema.fields_list:
            proto = f.proto
            in_union = proto.discriminantValue != NO_DISCRIMINANT
            if proto.which() == "group":
                gname = group_class_name(proto.name)  # stub-only name: not an attribute at runtime
                group = self._struct(f.schema, gname, path + (gname,), None, is_group=True)
                if parent_is_runtime_module and f.schema.node.struct.discriminantCount > 0:
                    # pycapnp exposes the group's union as ``<Parent>.<Group>`` (an enum); init() accepts its members
                    group.which_enum_path = path + (group_attr_name(proto.name),)
                groups.append(group)
                ftype: m.TypeRef = m.Named("struct", self._module_name(), path + (gname,))
            else:
                ftype = self._type(proto.slot.type, lambda f=f: f.schema)
            fields.append(m.Field(proto.name, ftype, in_union))
        return fields, groups

    # -------------------------------------------------------------------- types

    def _type(self, t: Any, get_schema: Any) -> m.TypeRef:
        which = t.which()
        if which in _PRIMS:
            return m.Prim(_PRIMS[which])
        if which == "list":
            elem_t = t.list.elementType
            return m.ListOf(self._type(elem_t, lambda: get_schema().elementType))
        if which in ("struct", "enum", "interface"):
            try:
                return self._named(which, get_schema())
            except self._capnp.KjException as exc:  # pragma: no cover - defensive
                self.warnings.append(f"cannot resolve a {which} type ({exc}); using Any")
                return m.Prim("any")
        return m.Prim("any")

    def _module_name(self) -> str:
        assert self._cur is not None
        return self._cur.name

    def _named(self, kind: str, schema: Any) -> m.Named:
        display = schema.node.displayName
        file_part, _, qualified = display.partition(":")
        if not qualified or "$" in qualified:
            raise self._capnp.KjException(f"unexpected node name {display!r}")
        module = module_name_for(file_part)
        if file_part != self._cur_rel and module not in self.modules:
            self._pending[file_part] = module
        if module != self._module_name():
            assert self._cur is not None
            self._cur.imports.add(module)
        return m.Named(kind, module, tuple(qualified.split(".")))

    # --------------------------------------------------------------- interfaces

    def _interface(self, schema: Any, name: str, path: tuple[str, ...], obj: Any) -> m.Interface:
        me = m.Named("interface", self._module_name(), path)
        iface = m.Interface(name=name, path=path)
        iface.superclasses = [self._named("interface", s) for s in schema.superclasses]
        iface.nested = self._nested(schema, obj, path)

        for mname, meth in schema.methods.items():
            method = self._method(me, mname, meth)
            iface.methods.append(method)
            # Implicit structs only exist as types in the stub; named ones are referenced where they live.
            if method.params_implicit:
                iface.nested.append(
                    self._struct(meth.param_type, method.params_ref.path[-1], method.params_ref.path, stub_only=True)
                )
            if method.results_implicit:
                iface.nested.append(
                    self._struct(meth.result_type, method.results_ref.path[-1], method.results_ref.path, is_results=True,
                                 stub_only=True)
                )

        seen: set[str] = set()
        iface.all_methods = list(self._collect_methods(schema, me, seen))
        return iface

    def _collect_methods(self, schema: Any, owner: m.Named, seen: set[str]) -> Iterable[m.Method]:
        for mname, meth in schema.methods.items():
            if mname not in seen:
                seen.add(mname)
                yield self._method(owner, mname, meth)
        for sup in schema.superclasses:
            yield from self._collect_methods(sup, self._named("interface", sup), seen)

    def _method(self, owner: m.Named, name: str, meth: Any) -> m.Method:
        def side(struct_schema: Any, suffix: str) -> tuple[list[m.Field], m.Named, bool]:
            fields, _ = self._fields(struct_schema, ())
            if struct_schema.node.scopeId == 0:  # implicit "<method>$Params" / "$Results"
                return fields, m.Named("struct", owner.module, owner.path + (f"_{name}_{suffix}",)), True
            return fields, self._named("struct", struct_schema), False

        params, params_ref, p_impl = side(meth.param_type, "Params")
        results, results_ref, r_impl = side(meth.result_type, "Results")
        return m.Method(name, owner, params, results, params_ref, results_ref, p_impl, r_impl)
