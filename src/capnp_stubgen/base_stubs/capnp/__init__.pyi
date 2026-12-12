"""Type stubs for pycapnp's public ``capnp`` namespace (see ``capnp.lib.capnp`` for the classes)."""

from . import lib as lib
from .lib.capnp import (
    KjException as KjException,
    SchemaLoader as SchemaLoader,
    SchemaParser as SchemaParser,
    TwoPartyClient as TwoPartyClient,
    TwoPartyServer as TwoPartyServer,
    _AsyncIoStream,
    add_import_hook as add_import_hook,
    cleanup_global_schema_parser as cleanup_global_schema_parser,
    deregister_all_types as deregister_all_types,
    kj_loop as kj_loop,
    load as load,
    read_multiple_bytes_packed as read_multiple_bytes_packed,
    register_type as register_type,
    remove_import_hook as remove_import_hook,
    run as run,
)
from typing import Any

AsyncIoStream = _AsyncIoStream
types: Any
