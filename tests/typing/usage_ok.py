"""Valid usage.  Must type-check cleanly under pyright and mypy *and* run for real against pycapnp."""
import asyncio
import socket
import typing as t
from typing import Any

import capnp
import calc_capnp
import uses_capnp
from sub import other_capnp

if t.TYPE_CHECKING:
    reveal_type = t.reveal_type
else:
    def reveal_type(x, *a, **k):
        return x


def check(cond: object, what: str) -> None:
    assert cond, what


class ValueImpl(calc_capnp.Value.Server):
    def __init__(self, v: float) -> None:
        self.v = v

    async def read(self, _context: Any, **kwargs: Any) -> float:
        return self.v


class CalcImpl(calc_capnp.Calculator.Server):
    async def ping(self, _context: Any, **kwargs: Any) -> None:
        return None

    async def evaluate(self, expression: calc_capnp.Calculator.Expression.Reader, _context: Any, **kwargs: Any):
        reveal_type(expression)
        return ValueImpl(expression.literal)

    async def add(self, a: float, b: float, _context: Any, **kwargs: Any) -> tuple[float, str]:
        return a + b, "ok"

    async def single(self, a: int, _context: Any, **kwargs: Any) -> int:
        return a * 2

    async def noargs_context(self, context: Any) -> None:
        return None

    async def takeCap(self, v: Any, p: calc_capnp.Point.Reader, _context: Any, **kwargs: Any):
        return p


def structs() -> None:
    msg = calc_capnp.Point.new_message(x=1.5, label="hi", color="green", tags=["a"], blob=b"x")
    reveal_type(msg.color)
    msg.opt.num = 5
    msg.color = "blue"
    msg.color = calc_capnp.Color.red
    msg.inner = {"a": 3}
    msg.nested = [{"x": 1.0}]
    msg.tags[0] = "t"
    nested = msg.init("nested", 2)
    nested[0].x = 4.0
    msg.init("inner").a = 7
    msg.init("tags", 3)
    r = msg.as_reader()
    check(r.nested[0].x == 4.0, "nested")
    check(r.color == "blue" or r.color == "red", "enum compare")
    check(r.opt.which == "num", "which")
    check(r.opt.which == calc_capnp.Point.Opt.num, "which enum")
    with calc_capnp.Point.from_bytes(msg.to_bytes()) as rr:
        check(rr.x == 1.5, "from_bytes")
    with calc_capnp.Point.from_bytes(msg.to_bytes(), builder=True) as bb:
        bb.x = 2.0
    check(calc_capnp.Point.from_bytes_packed(msg.to_bytes_packed()).label == "hi", "packed")
    check(calc_capnp.answer == 42 and calc_capnp.greeting == "hi", "consts")
    expr = calc_capnp.Calculator.Expression.new_message(literal=2.0)
    check(expr.which == calc_capnp.Calculator.Expression.Union.Literal, "union enum")


async def rpc() -> None:
    a, b = socket.socketpair()
    sa = await capnp.AsyncIoStream.create_connection(sock=a)
    sb = await capnp.AsyncIoStream.create_connection(sock=b)
    server = capnp.TwoPartyServer(sa, bootstrap=CalcImpl())
    client = capnp.TwoPartyClient(sb)
    cap = client.bootstrap().cast_as(calc_capnp.Calculator)
    reveal_type(cap)
    r = await cap.add(a=1.0, b=2.0)
    check(r.sum == 3.0 and r.note == "ok", "multi-result tuple")
    check((await cap.single(4)).r == 8, "single result + positional arg")
    await cap.noargs()
    await cap.ping()  # inherited from Base
    ev = cap.evaluate(expression={"literal": 7.0})
    check((await ev.value.read()).value == 7.0, "pipelined capability call")
    res = await cap.takeCap(v=ValueImpl(1.0), p=calc_capnp.Point.new_message(x=9.0))
    check(res.p2.x == 9.0, "struct round trip")
    pr = cap.takeCap(v=ValueImpl(1.0), p={"x": 2.0})
    reveal_type(pr.p2)  # struct pipeline: attribute access is fine, awaiting it is not
    req = cap.add_request()
    req.a = 5.0
    req.b = 6.0
    check((await req.send()).sum == 11.0, "request/send")
    base = cap.upcast(calc_capnp.Base)
    await base.ping()
    del server


async def main() -> None:
    await rpc()


def other() -> None:
    h = uses_capnp.Holder.new_message()
    h.m = "a"
    h.r = other_capnp.Remote.new_message(v=1)
    check(h.r.v == 1, "cross-file struct")


structs()
other()
asyncio.run(capnp.run(main()))
print("usage_ok: all runtime checks passed")
