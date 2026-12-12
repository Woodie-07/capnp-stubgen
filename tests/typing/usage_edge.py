from typing import Any
import edge_capnp as e

w = e.Weird.new_message(str="s", list=[1, 2], items=[{"float": 1.0}], nums=[1.5], texts=["a"])
reveal_type(w.float)          # float, even though the field is called 'float'
reveal_type(w.str)
reveal_type(w.list)
reveal_type(w.nums)
reveal_type(w.x)
reveal_type(w.grp)
reveal_type(w.grp.a)
reveal_type(w.which)
reveal_type(w.init("items", 2))
reveal_type(w.init_resizable_list("items"))
reveal_type(w.init("grp"))
w.str = "ok"
reveal_type(getattr(w, "class"))


class W(e.Weirder.Server):
    async def bytes(self, str: str, _context: Any, **kw: Any) -> list[str]:
        return [str]

    async def ints(self, xs, _context, **kw):
        reveal_type(xs)
        return [1], 2

    async def empty(self, _context: Any, **kw: Any) -> None: ...


class C(e.Child.Server):
    async def c(self, arg, _context, **kw):
        reveal_type(arg)
        return arg
    async def b(self, _context: Any, **kw: Any) -> None: ...
    async def l(self, _context: Any, **kw: Any) -> int:
        return 1
    async def r(self, _context: Any, **kw: Any) -> int:
        return 2


async def client(cap: e.Weirder.Client, ch: e.Child.Client, gen: e.UsesGen.Client) -> None:
    r = await cap.bytes(str="x")
    reveal_type(r.list)
    reveal_type((await cap.ints(xs=[1, 2])).count)
    reveal_type(await cap.empty())
    reveal_type(cap.import_request())      # keyword-named method still has its _request form
    reveal_type(getattr(cap, "import"))
    reveal_type(await ch.l())               # inherited from Left through Both
    reveal_type(await ch.r())               # inherited from Right through Both
    reveal_type(ch.c(arg=ch))               # a Child is accepted where a Left is expected
    up = ch.upcast(e.Left)
    reveal_type(up)
    reveal_type((await gen.g()).gen)
    inner = e.Holder2.new_message().z
    reveal_type(inner)
    reveal_type(await inner.deep(s="x"))
    ub = e.UsesBox.new_message(b={"v": "hello"})
    reveal_type(ub.b)
    reveal_type(ub.b.v)
