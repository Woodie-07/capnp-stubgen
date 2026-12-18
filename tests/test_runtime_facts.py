"""Pin the pycapnp behaviours the stubs rely on.

Each snippet runs in its own interpreter (some of these facts are hard aborts).  If a future pycapnp changes
one of them, the corresponding stub rule needs revisiting.
"""
from __future__ import annotations

import os
import subprocess
import sys
import textwrap
from pathlib import Path

SCHEMAS = Path(__file__).parent / "schemas"


def run(code: str) -> subprocess.CompletedProcess[str]:
    env = {**os.environ, "PYTHONPATH": str(SCHEMAS), "PYTHONWARNINGS": "ignore"}
    return subprocess.run([sys.executable, "-c", textwrap.dedent(code)], capture_output=True, text=True, env=env)


def ok(code: str) -> None:
    r = run(code)
    assert r.returncode == 0, r.stderr[-1500:]


def aborts(code: str) -> None:
    r = run(code)
    assert r.returncode != 0 and "KjException" not in r.stderr.split("terminate")[0] + "", r.stderr[-500:]
    assert r.returncode < 0 or "terminate" in r.stderr or "what()" in r.stderr, r.stderr[-500:]


def test_init_on_primitive_void_enum_members_raises() -> None:
    ok("""
        import capnp, unions_capnp as u
        for f in ("num", "none", "kind", "other"):
            try: u.Sh.new_message().init(f)
            except capnp.KjException: pass
            else: raise SystemExit(f"init({f!r}) unexpectedly worked")
    """)


def test_init_struct_list_group_and_sized_blob_members_work() -> None:
    ok("""
        import capnp, unions_capnp as u
        m = u.Sh.new_message(); m.init("pt"); assert m.which == "pt"
        m = u.Sh.new_message(); m.init("ls", 3); assert m.which == "ls"
        m = u.Sh.new_message(); m.init("grp"); m.grp.init("p"); assert m.grp.which == "p"
        m = u.Sh.new_message(); assert len(m.init("text", 5)) == 5 and m.which == "text"
        m = u.Sh.new_message(); assert len(m.init("data", 3)) == 3 and m.which == "data"
    """)


def test_init_accepts_which_enum_of_the_owning_builder_only() -> None:
    ok("""
        import capnp, unions_capnp as u
        o = u.OnlyU.new_message(); o.init(u.OnlyU.Union.Sub); assert o.which == u.OnlyU.Union.Sub
        u.Sh.new_message().grp.init(u.Sh.Grp.p)
        try: u.Sh.new_message().init(u.Sh.Grp.p)       # group enum on the parent: no such member
        except capnp.KjException: pass
        else: raise SystemExit("group enum accepted by the parent")
        try: u.OnlyU.new_message().init(u.OnlyU.Union.Lit)   # primitive member
        except capnp.KjException: pass
        else: raise SystemExit("primitive member accepted")
    """)


def test_dict_into_inactive_struct_union_member_raises_but_builder_and_new_message_work() -> None:
    ok("""
        import capnp, unions_capnp as u
        try: u.Sh.new_message().pt = {"x": 1}
        except capnp.KjException: pass
        else: raise SystemExit("dict assignment to an inactive union member worked")
        m = u.Sh.new_message(); m.pt = u.Pt.new_message(x=1)
        m = u.Sh.new_message(); m.pt = u.Pt.new_message(x=1).as_reader()
        u.Sh.new_message(pt={"x": 1})
        m = u.Sh.new_message(); m.init("pt"); m.pt = {"x": 2}       # fine once active (the stub is stricter)
    """)


def test_from_bytes_is_a_context_manager_but_packed_is_not() -> None:
    ok("""
        import capnp, calc_capnp as c
        m = c.Point.new_message(x=1.0)
        cm = c.Point.from_bytes(m.to_bytes())
        assert hasattr(cm, "__enter__") and not hasattr(cm, "x")
        r = c.Point.from_bytes_packed(m.to_bytes_packed()); assert r.x == 1.0
    """)


def test_pipelining_a_primitive_field_aborts_the_interpreter() -> None:
    r = run("""
        import asyncio, socket, capnp, calc_capnp as m
        class C(m.Calculator.Server):
            async def add(self, a, b, _context, **kw): return a + b, "x"
        async def main():
            a, b = socket.socketpair()
            sa = await capnp.AsyncIoStream.create_connection(sock=a)
            sb = await capnp.AsyncIoStream.create_connection(sock=b)
            capnp.TwoPartyServer(sa, bootstrap=C())
            cap = capnp.TwoPartyClient(sb).bootstrap().cast_as(m.Calculator)
            cap.add(a=1.0, b=2.0).sum
        asyncio.run(capnp.run(main()))
    """)
    assert r.returncode != 0 and "Can only pipeline on struct and interface fields" in r.stderr, r.stderr[-400:]


def test_init_resizable_list_aborts_for_non_struct_lists() -> None:
    r = run("""
        import capnp, calc_capnp as m
        m.Point.new_message().init_resizable_list("tags")
    """)
    assert r.returncode != 0, "expected an abort"


def test_server_methods_must_be_coroutines() -> None:
    r = run("""
        import asyncio, socket, capnp, calc_capnp as m
        class C(m.Calculator.Server):
            def single(self, a, _context, **kw): return a
        async def main():
            a, b = socket.socketpair()
            sa = await capnp.AsyncIoStream.create_connection(sock=a)
            sb = await capnp.AsyncIoStream.create_connection(sock=b)
            capnp.TwoPartyServer(sa, bootstrap=C())
            cap = capnp.TwoPartyClient(sb).bootstrap().cast_as(m.Calculator)
            try: await asyncio.wait_for(cap.single(a=1), 5)
            except BaseException as e: print("FAILED:", type(e).__name__); raise SystemExit(0)
            print("WORKED")
        asyncio.run(capnp.run(main()))
    """)
    assert "FAILED" in r.stdout and "WORKED" not in r.stdout, (r.stdout, r.stderr[-400:])


def test_which_lives_on_the_union_and_calling_it_returns_a_str() -> None:
    ok("""
        import capnp, optcfg_capnp as oc
        b = oc.OptionalDeviceConfig.new_message(); b.deviceId.val = "x"; cfg = b.as_reader()
        for expr in ('cfg.which', 'cfg.which("deviceId")'):          # no union at this level
            try: eval(expr)
            except capnp.KjException as e: assert "non-union" in str(e), e
            else: raise SystemExit(expr + " unexpectedly worked")
        assert cfg.deviceId.which == "val" and cfg.deviceId.which() == "val"
        assert type(cfg.deviceId.which()) is str
        assert cfg.running.which == "none"                          # unset union -> first member
        try: cfg.deviceId.which("x")
        except TypeError: pass
        else: raise SystemExit("which() accepted an argument")
    """)
