from typing import Any
import calc_capnp
from calc_capnp import Calculator, Value
import capnp
import unions_capnp as un
import optcfg_capnp as oc

msg = calc_capnp.Point.new_message()


class ValueImpl(Value.Server):
    async def read(self, _context: Any, **kwargs: Any) -> float:
        return 1.0


async def client_side(cap: Calculator.Client, pt: calc_capnp.Point.Reader) -> None:
    calc_capnp.Point.new_message(x="not a float")  # E1 wrong kwarg type
    calc_capnp.Point.new_message(nope=1)  # E2 unknown field
    msg.nope  # E3 unknown attribute
    msg.x = "s"  # E4 wrong assignment type
    msg.init("nope")  # E5 unknown field name for init
    msg.init("tags")  # E6 list init needs a size
    msg.init_resizable_list("tags")  # E7 aborts the interpreter for non-struct lists
    pt.x = 1.0  # E8 readers are read-only
    msg.color = "purple"  # E9 not an enumerant
    calc_capnp.Point.from_bytes(msg.to_bytes()).x  # E10 forgot the `with`
    msg.tags[0] = 5  # E11 list element type
    cap.add(a="x")  # E12 wrong argument type
    cap.nope()  # E13 unknown method
    cap.add(zzz=1.0)  # E14 unknown keyword (KjException at runtime)
    pr = cap.add(a=1.0, b=2.0)
    pr.sum  # E15 primitive pipelining aborts the interpreter
    (await pr).nope  # E16 unknown result field
    cap.takeCap(v=cap, p={})  # E17 wrong capability interface (KjException at runtime)
    cap.evaluate(expression={"literal": 1.0}).value.nope  # E18 unknown method on pipelined cap
    cap.cast_as(Value).add  # E19 Value has no 'add'
    capnp.TwoPartyClient(5)  # E20 not a stream


class SyncImpl(Calculator.Server):
    def add(self, a: float, b: float, _context: Any, **kwargs: Any) -> tuple[float, str]:  # E21 must be a coroutine
        return a + b, "x"


class WrongParam(Calculator.Server):
    async def single(self, a: str, _context: Any, **kwargs: Any) -> int:  # E22 param is Int32
        return 1


class WrongReturn(Calculator.Server):
    async def single(self, a: int, _context: Any, **kwargs: Any) -> str:  # E23 result is Int32
        return "x"


def unions_bad() -> None:
    m = un.Sh.new_message()
    m.init("num")  # E24 init() on a primitive member raises KjException
    m.init("none")  # E25 ... and on a Void member
    m.init("kind")  # E26 ... and on an enum member
    m.pt = {"x": 1}  # E27 a dict into a union member that is not active raises KjException
    m.init(un.Sh.Grp.p)  # E28 the group's enum belongs to the group builder, not its parent
    m.grp.init(un.Sh.Grp.a)  # E29 a primitive member of the group
    un.OnlyU.new_message().init(un.OnlyU.Union.Lit)  # E30 a primitive member via the enum


def which_bad(cfg: oc.OptionalDeviceConfig.Reader, sh: un.Sh.Reader) -> None:
    cfg.which("deviceId")  # E31 this struct has no union of its own (KjException); use cfg.deviceId.which
    cfg.which  # E32 same: only the groups have a union
    sh.which("num")  # E33 which() takes no arguments
