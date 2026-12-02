# hasattrs

[![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-blue.svg)](https://www.python.org/downloads/)
[![Tests](https://github.com/eddiethedean/hasattrs/actions/workflows/tests.yml/badge.svg)](https://github.com/eddiethedean/hasattrs/actions/workflows/tests.yml)
[![Lint](https://github.com/eddiethedean/hasattrs/actions/workflows/lint.yml/badge.svg)](https://github.com/eddiethedean/hasattrs/actions/workflows/lint.yml)

Validate third-party objects where your application loads them. `hasattrs` reports missing members, methods that cannot be called, and incompatible call signatures. It also checks optional capabilities so the host can choose a fallback.

```sh
pip install hasattrs
```

## Validate a storage plugin

This host requires `read` and calls `write(key, value, ttl=60)`. It enables batch reads when the plugin exposes `read_many`.

```python
from hasattrs import Call, Requirements, ValidationError, check, require

STORAGE = Requirements(
    methods=("read",),
    calls=(Call("write", positional=2, keywords=("ttl",)),),
)
CAPABILITIES = {"batch": Requirements(methods=("read_many",))}


class MemoryStorage:
    def __init__(self) -> None:
        self.data: dict[str, bytes] = {}

    def read(self, key: str) -> bytes:
        return self.data[key]

    def write(self, key: str, value: bytes, *, ttl: int | None = None) -> None:
        self.data[key] = value


plugin = MemoryStorage()
report = require(plugin, STORAGE, capabilities=CAPABILITIES)
batch_enabled = report.capabilities["batch"].ok  # False, so use individual reads

plugin.write("greeting", b"hello", ttl=60)
assert plugin.read("greeting") == b"hello"
```

A plugin with `read = None` and a `write` method that lacks `ttl` produces both errors together. The exception exposes the same structured report as `check()`.

```python
class BrokenStorage:
    read = None

    def write(self, key: str, value: bytes) -> None:
        pass


try:
    require(BrokenStorage(), STORAGE, capabilities=CAPABILITIES)
except ValidationError as error:
    for issue in error.report.issues:
        print(issue.code, issue.member)
```

```text
not_callable read
incompatible_signature write
```

Plugin authors can run the host's contract in pytest and get the same diagnostics.

```python
def test_plugin_meets_storage_contract() -> None:
    assert require(MemoryStorage(), STORAGE).ok
```

For a one-off check, pass requirements directly, such as `check(plugin, methods=("read", "write"))`.

## Reuse a typing protocol

`Requirements.from_protocol()` collects declared and inherited member names from an existing `Protocol`. Use `methods` to require callability and `calls` to specify the call shapes your host uses.

```python
from typing import Protocol

from hasattrs import Call, Requirements, check


class Readable(Protocol):
    def read(self, key: str) -> bytes: ...


class Storage(Readable, Protocol):
    namespace: str


contract = Requirements.from_protocol(Storage, calls=(Call("read", positional=1),))
report = check(plugin, contract)  # MemoryStorage is missing namespace
```

## Runtime API

| API | Behavior |
| --- | --- |
| `Requirements(attrs=..., methods=..., calls=...)` | Reusable requirements. Attributes may hold any value, including `None`. Method requirements require a callable value. |
| `Call(name, positional=0, keywords=())` | One expected call shape. A member can have several expected shapes. |
| `check(obj, requirements=None, *, attrs=..., methods=..., calls=..., capabilities=...)` | Return a `Report` with every required failure and the outcome of each optional group. Keyword requirements extend any supplied `Requirements`. |
| `require(obj, ...)` | Return the same report when required checks pass, or raise `ValidationError` with the report attached. |
| `Report` | `.ok` reflects required checks, `.issues` lists their failures, and `.capabilities` maps group names to `CapabilityReport` objects with their own `.ok` and `.issues`. |
| `Issue` | `.code`, `.member`, and `.message` identify each failure. `.call` and `.cause` provide details when available. |

Issue codes are `missing_attribute`, `not_callable`, `lookup_error`, `incompatible_signature`, and `signature_unavailable`. Attribute lookup uses `getattr`, which can run properties and `__getattr__`. An `AttributeError` indicates a missing member. Other lookup exceptions are reported with the original exception in `.cause`.

`Call` checks the argument shape recorded by `inspect.signature` without invoking the method. An unavailable signature fails an explicit shape check. Plugin tests still cover argument values, return types, and application behavior such as expiration.

## Upgrading from 0.1.x

- Python 3.11 or newer is required. Python 3.11 and 3.12 use `typing_extensions` for protocol introspection. Python 3.13 and newer use the standard library.
- `has_attrs(obj, names)`, `has_abc_attrs(obj, abc)`, and named helpers such as `has_mapping_attrs()` still check for attribute presence. For example, `has_hashable_attrs([])` returns `True` because a list exposes `__hash__ = None`. `check([], methods=("__hash__",))` reports that the member must be callable.
- `has_abc_attrs()` still accepts a `collections.abc` class, the corresponding `typing` alias, or the exact string name, such as `"Mapping"`. The deprecated `has_byte_string_attrs()` uses the same checklist as `has_sequence_attrs()`.

## Development

```sh
uv sync --locked
make check
```

See [CONTRIBUTING.md](CONTRIBUTING.md) for development and release commands and [CHANGELOG.md](CHANGELOG.md) for version history.

Hasattrs is maintained by Odos Matthews and distributed under the [MIT license](LICENSE.md).
