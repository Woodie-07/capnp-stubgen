"""Run in a subprocess: import schemas through pycapnp's import hook and dump what really exists."""
import importlib, json, sys, warnings

warnings.simplefilter("ignore")
import capnp  # noqa: E402,F401
from capnp.lib import capnp as L  # noqa: E402

root, modules = sys.argv[1], sys.argv[2:]
sys.path.insert(0, root)


def pub(obj):
    return sorted(n for n in dir(obj) if not n.startswith("_"))


def struct_shape(sm):
    msg = sm.new_message()
    return {
        "kind": "struct",
        "attrs": pub(sm),
        "builder": pub(msg),
        "reader": pub(msg.as_reader()),
    }


def describe(obj):
    if isinstance(obj, L._StructModule):
        return struct_shape(obj)
    if isinstance(obj, L._InterfaceModule):
        s = obj.schema
        return {"kind": "interface", "attrs": pub(obj), "methods": sorted(s.methods_inherited),
                "own_methods": sorted(s.methods), "supers": [x.node.displayName for x in s.superclasses]}
    if isinstance(obj, L._EnumModule):
        return {"kind": "enum", "attrs": pub(obj)}
    return {"kind": "value", "type": type(obj).__name__}


def walk(obj, out, path):
    out[path] = describe(obj)
    if isinstance(obj, (L._StructModule, L._InterfaceModule)):
        for n in obj.schema.node.nestedNodes:
            child = getattr(obj, n.name, None)
            if child is not None and hasattr(child, "schema"):
                walk(child, out, path + "." + n.name)


result = {}
for name in modules:
    mod = importlib.import_module(name)
    shape = {}
    for n in mod._nodeProto.nestedNodes:
        walk(getattr(mod, n.name), shape, n.name) if hasattr(getattr(mod, n.name), "schema") else shape.__setitem__(
            n.name, describe(getattr(mod, n.name)))
    result[name] = shape
print(json.dumps(result))
