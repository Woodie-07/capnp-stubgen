"""Plain-data intermediate representation of a Cap'n Proto schema file.

The loader (``loader.py``) fills it from pycapnp's schema introspection and the
emitter (``emit.py``) turns it into ``.pyi`` text.  Keeping the two apart means
the emitter can be tested without pycapnp and a different front end (for
instance a ``capnp compile`` plugin) could be added later.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Union


@dataclass(frozen=True)
class Prim:
    """void / bool / int / float / text / data / any (AnyPointer, generic parameters)."""

    kind: str


@dataclass(frozen=True)
class ListOf:
    elem: "TypeRef"


@dataclass(frozen=True)
class Named:
    """A reference to a struct, enum or interface (possibly in another file)."""

    kind: str  # "struct" | "enum" | "interface"
    module: str  # dotted python module, e.g. "calc_capnp" or "sub.other_capnp"
    path: tuple[str, ...]  # qualified name inside the module, e.g. ("Calculator", "Expression")

    def child(self, name: str) -> "Named":
        return Named(self.kind, self.module, self.path + (name,))


TypeRef = Union[Prim, ListOf, Named]


@dataclass
class Field:
    name: str
    type: TypeRef
    in_union: bool = False


@dataclass
class GroupAttr:
    """The runtime attribute pycapnp creates on a struct for each of its groups (``Point.Opt``).

    A group that contains a union becomes an ``enum.Enum`` of the union's members (``members`` set);
    a plain group becomes a ``_StructModule`` (``members`` is None).
    """

    name: str  # runtime attribute name, e.g. "Opt"
    members: list[tuple[str, int]] | None = None


@dataclass
class Struct:
    name: str
    path: tuple[str, ...]
    fields: list[Field] = field(default_factory=list)
    nested: list["Decl"] = field(default_factory=list)
    has_union: bool = False
    groups: list[GroupAttr] = field(default_factory=list)
    # Enum class (path inside the module) whose members ``init()`` accepts in place of a field name, and
    # whether its member names are the field names capitalised (``Union``) or as written (a group's enum).
    which_enum_path: tuple[str, ...] | None = None
    which_enum_capitalised: bool = False
    # Members of the ``Union`` enum pycapnp adds when a struct consists of nothing but an unnamed union.
    union_enum: list[tuple[str, int]] | None = None
    is_group: bool = False
    # Stub-only structs (groups, implicit RPC method structs) are not attributes of the runtime module,
    # so they get no ``new_message`` / ``from_bytes`` / ... factories.
    stub_only: bool = False
    # Synthetic structs hold the implicit parameter / result structs of RPC methods.
    # Their ``Reader`` derives from ``_Response`` when ``is_results`` is set.
    is_results: bool = False


@dataclass
class Enum:
    name: str
    path: tuple[str, ...]
    enumerants: list[str] = field(default_factory=list)


@dataclass
class Const:
    name: str
    type: TypeRef


@dataclass
class Method:
    name: str
    owner: Named  # the interface that declares it (differs from the current one for inherited methods)
    params: list[Field]
    results: list[Field]
    params_ref: Named  # struct holding the parameters (implicit ``_<m>_Params`` or a named struct)
    results_ref: Named
    params_implicit: bool = True
    results_implicit: bool = True


@dataclass
class Interface:
    name: str
    path: tuple[str, ...]
    superclasses: list[Named] = field(default_factory=list)
    methods: list[Method] = field(default_factory=list)  # declared here
    all_methods: list[Method] = field(default_factory=list)  # declared here + inherited (what a Server implements)
    nested: list["Decl"] = field(default_factory=list)  # nested types and the implicit method structs


Decl = Union[Struct, Enum, Interface, Const]


@dataclass
class Module:
    name: str  # dotted python module name, e.g. "calc_capnp"
    source: str  # schema path as pycapnp knows it, e.g. "calc.capnp"
    decls: list[Decl] = field(default_factory=list)
    imports: set[str] = field(default_factory=set)  # other generated modules this one refers to
