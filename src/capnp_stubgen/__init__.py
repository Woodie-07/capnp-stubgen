"""capnp-stubgen: generate ``.pyi`` type stubs (including RPC interfaces) for pycapnp schemas."""

__version__ = "0.1.0"

from .api import generate_stubs, write_stubs  # noqa: E402,F401
