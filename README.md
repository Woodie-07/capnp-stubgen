# capnp-stubgen (oops! all claude)

While developing a project using pycapnp for the first time, I found the lack of type hints made it significantly harder to learn how to use the library and to catch problems. I tried some existing stub generator tools, but they both seemed to be significantly lacking in features, particularly around RPC. So, I asked Claude Sonnet 5.5 Medium in the chat web UI to write one and this is the result, after ~19m total of working and hitting the free usage limit twice.

From my initial usage, it seems very powerful, providing type hints for every feature I need to use for RPC and even flagging problems with RPC function signatures which would seem valid based on the 'Quickstart' section of the pycapnp documentation.

Claude README starts now...

Generates `.pyi` type stubs for [pycapnp](https://github.com/capnproto/pycapnp) schemas, **including RPC
interfaces**, so editors and type checkers see real types instead of a dynamically built module.

pycapnp builds `calc_capnp` at import time from `calc.capnp`, and ships no type information of its own, so a language
server sees `Unknown` for everything. This tool reads your schemas with pycapnp's own `SchemaParser` and writes stubs
that match what the runtime will produce. It also ships stubs for pycapnp's core API (`capnp.*`).

```console
$ pip install pycapnp-stubgen
$ capnp-stubgen schemas/calc.capnp -I schemas -o typings
```

Then tell your checker where `typings/` is:

| Tool | Setting |
|---|---|
| pyright / Pylance | `pyrightconfig.json`: `{"stubPath": "typings", "reportMissingModuleSource": "none"}` (`typings` is the default) |
| mypy | `mypy.ini`: `mypy_path = typings` |

`reportMissingModuleSource` is silenced because pyright warns that a stub-only module has no `.py` source; a `.capnp`
schema never will.

`-I` must name the same directories you put on `sys.path` at runtime: module names are derived from file paths relative
to them (`sub/other.capnp` is `import sub.other_capnp`). Schemas that the given files import are discovered and stubbed
automatically. `--check` verifies stubs are current without writing (for CI).

## What you get

```python
cap = client.bootstrap().cast_as(calc_capnp.Calculator)   # -> Calculator client, fully typed
r = await cap.add(a=1.0, b=2.0)                           # r.sum: float, r.note: str
ev = cap.evaluate(expression={"literal": 7.0})
v = (await ev.value.read()).value                         # pipelined call, v: float

class Impl(calc_capnp.Calculator.Server):                 # parameter types are inferred in the override
    async def add(self, a, b, _context, **kwargs): ...
```

* Structs: `Reader` / `Builder` with typed fields, `new_message(...)` keyword arguments, `init(...)` overloads per
  field, enums (assignable by name, ordinal, or enum value), lists, unions (`which`) and the `Union` / group enums
  pycapnp attaches to structs, constants, nested types, cross-file references.
* Interfaces: typed `Client` (own and inherited methods, `<method>_request()`), `Server` base class (both the
  `foo(...)` and `foo_context(context)` spellings), typed promises with **pipelined fields**, per-method params /
  results structs, `cast_as` / `upcast`, interface inheritance (multiple, across files), interfaces nested in structs.

## Things the stubs know about pycapnp that its docs don't say

Found by probing pycapnp 2.2.4 while building this; each is enforced by the stubs or covered by a test:

* **Server methods must be `async def`.** A plain `def` fails at call time ("not a coroutine"); older examples use plain `def`.
* **Awaiting is not the only way to misuse a promise:** touching a *primitive* result field on a promise
  (`cap.add(...).sum`) or on a pipelined struct **aborts the interpreter** (uncaught C++ exception). Promises therefore
  declare only struct- and interface-typed fields.
* **`init("member")` only works for struct, list, group, `Text` and `Data` members.** On a primitive, `Void` or enum
  member it raises `KjException`; select those by assignment (`msg.num = 3`). `init` also accepts the owning builder's
  which-enum in place of the name (`o.init(Shape.Union.Sub)`, `msg.grp.init(Shape.Grp.p)`). All of this is typed.
* **Assigning a dict to a struct-typed union member that isn't the active one raises** ("union member which is not
  currently initialized"), while a Builder/Reader, `new_message(member={...})`, and `init("member")` all work. The
  stubs therefore reject `msg.pt = {...}`. This is slightly stricter than the runtime, which accepts the dict once
  the member is already active; use `msg.pt.x = ...` or `init` there.
* `Struct.from_bytes(...)` returns a *context manager*, but `from_bytes_packed(...)` returns the reader directly.
* `init_resizable_list` aborts the interpreter unless the list's elements are structs.
* Enum fields read back as `_DynamicEnum` (equal to both the name and the ordinal), not `str`.
* A schema with a compile error makes pycapnp call `std::terminate`; the CLI validates each schema in a subprocess
  first so you get an error message instead of a crash.

## Limitations

* **Generics** are not supported: type parameters become `Any` (the output is valid, just loose).
* Struct arguments given as dicts are typed `Mapping[str, Any]`; keys are not checked (no TypedDict yet).
* `which` cannot narrow the union members to a single type.
* Unimplemented `Server` methods are not reported (a method may be spelled two ways, so neither can be abstract).
* Fields / methods whose names are Python keywords or collide with builder members (`schema`, `which`, `init`, ...)
  are only reachable dynamically (`__getattr__` fallback), so they are `Any`.
* Constants nested inside a struct or interface are not reachable through pycapnp and are not stubbed; list-, enum-
  and interface-typed top-level constants are typed `Any`.
* Streaming methods and other rarely used RPC features were not exercised.
* Verified with: pycapnp 2.2.4, Python 3.12, pyright 1.1.414, mypy 2.4.1. Pylance (pyright-based) and PyCharm were not
  tried; other Python versions were not tested.

## How it is tested (`pytest`)

* **Runtime conformance:** the real schemas are imported in a subprocess and every attribute the generated stubs declare
  is compared with what exists at runtime, and the reverse. The suite was mutation-tested (deleting a field, adding a
  phantom method, ...) to confirm it fails when it should.
* **Type checking:** a valid-usage file passes pyright and mypy with zero errors; a file of 23 deliberate mistakes
  (including the three that crash at runtime) is rejected line by line by both.
* **Runtime facts:** `tests/test_runtime_facts.py` pins each pycapnp quirk the stubs depend on (aborts, `init` rules,
  async servers, ...), so a pycapnp release that changes one is noticed.
* **Execution:** that same valid-usage file is *run* against real pycapnp, over a real RPC connection.

## Layout

`loader.py` (pycapnp schema -> IR) · `model.py` (IR) · `emit.py` (IR -> `.pyi`) · `base_stubs/capnp/` (hand-written core
stubs) · `cli.py`
