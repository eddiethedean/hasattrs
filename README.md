# hasattrs

[![PyPI version](https://img.shields.io/pypi/v/hasattrs)](https://pypi.org/project/hasattrs/)
[![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-blue)](https://www.python.org/downloads/)
[![Tests](https://github.com/eddiethedean/hasattrs/actions/workflows/tests.yml/badge.svg?branch=main)](https://github.com/eddiethedean/hasattrs/actions/workflows/tests.yml)
[![MIT license](https://img.shields.io/badge/license-MIT-green)](https://github.com/eddiethedean/hasattrs/blob/main/LICENSE.md)

**Validate plugins and adapters when your application loads them.** Define the attributes and calls your application depends on, then get a report that pinpoints missing members, incompatible signatures, and unavailable optional features.

Version 0.2.0 adds reusable runtime contracts, including call-shape checks and requirements derived from `typing.Protocol`.

[Quickstart](#quickstart) · [Plugin example](#validate-a-storage-plugin) · [Protocols](#reuse-a-typing-protocol) · [API reference](#api-reference) · [Migration](#upgrade-from-01x)

## Install

Install from PyPI with Python 3.11 or newer.

```sh
python -m pip install hasattrs
```

## Quickstart

Your application needs a callable `read` and expects to call `write(key, value, overwrite=True)`. One `check()` reports both problems with this adapter.

```python
from hasattrs import Call, check


class LegacyStorage:
    read = None

    def write(self, key: str, value: bytes) -> None:
        pass


report = check(
    LegacyStorage(),
    methods=("read",),
    calls=(Call("write", positional=2, keywords=("overwrite",)),),
)
assert not report.ok

for issue in report.issues:
    print(issue.code, issue.member)
```

```text
not_callable read
incompatible_signature write
```

Use `check()` when you want to inspect or log the report. Use `require()` when a failed required check should stop the plugin from loading. It raises `ValidationError` with a readable message and the complete report on `error.report`.

| What your app needs | What to declare |
| --- | --- |
| An attribute is present, even if its value is `None` | `attrs=("name",)` |
| A member is callable | `methods=("read",)` |
| A member accepts a specific call | `calls=(Call("write", positional=2, keywords=("overwrite",)),)` |
| A group of checks can enable an optional feature | `capabilities={"batch": Requirements(methods=("read_many",))}` |

## Validate a storage plugin

Declare the storage contract once. Validate it when an adapter is loaded, and use the capability report to choose between a batch read and individual reads.

```python
from hasattrs import Call, Requirements, require

STORAGE = Requirements(
    calls=(
        Call("read", positional=1),
        Call("write", positional=2, keywords=("overwrite",)),
    ),
)
OPTIONAL = {"batch": Requirements(calls=(Call("read_many", positional=1),))}


class MemoryStorage:
    def __init__(self) -> None:
        self.data: dict[str, bytes] = {}

    def read(self, key: str) -> bytes:
        return self.data[key]

    def write(self, key: str, value: bytes, *, overwrite: bool = False) -> None:
        if overwrite:
            self.data[key] = value
        else:
            self.data.setdefault(key, value)


plugin = MemoryStorage()
report = require(plugin, STORAGE, capabilities=OPTIONAL)
plugin.write("greeting", b"hello", overwrite=True)
keys = ("greeting",)

if report.capabilities["batch"].ok:
    read_many = getattr(plugin, "read_many")
    values = read_many(keys)
else:
    values = [plugin.read(key) for key in keys]

assert values == [b"hello"]
```

Here the required checks pass and `report.capabilities["batch"].ok` is `False`. Its `.issues` explains why the batch path is unavailable. Save the example as `storage.py` to reuse the same contract in a pytest test.

```python
from hasattrs import require
from storage import STORAGE, MemoryStorage


def test_storage_contract() -> None:
    require(MemoryStorage(), STORAGE)
```

## Reuse a typing protocol

`Requirements.from_protocol()` collects declared and inherited member names from a `typing.Protocol`. Add `methods` or `calls` for the members that must be callable or accept a specific call shape. Both ordinary protocols and protocols decorated with `@runtime_checkable` work here.

```python
from typing import Protocol

from hasattrs import Call, IssueCode, Requirements, check


class Readable(Protocol):
    def read(self, key: str) -> bytes: ...


class NamedStorage(Readable, Protocol):
    name: str


class Snapshot:
    def read(self, key: str) -> bytes:
        return b"snapshot"


contract = Requirements.from_protocol(NamedStorage, calls=(Call("read", positional=1),))
(issue,) = check(Snapshot(), contract).issues
assert (issue.code, issue.member) == (IssueCode.MISSING_ATTRIBUTE, "name")
```

## API reference

| API | Behavior |
| --- | --- |
| `Requirements(attrs=..., methods=..., calls=...)` | Stores a reusable interface definition. A single name or an iterable of names works for `attrs` and `methods`. |
| `Call(name, *, positional=0, keywords=())` | Describes one call using its positional argument count and keyword names. Supply multiple `Call` instances to check multiple shapes for a member. |
| `check(obj, requirements=None, *, attrs=..., methods=..., calls=..., capabilities=...)` | Returns a `Report`. Inline requirements extend any supplied `Requirements`. |
| `require(obj, ...)` | Returns the report when required checks pass. Otherwise, raises `ValidationError` with all required failures. |
| `Report` | `.ok` and `.issues` describe the required checks. `.capabilities` maps each optional group to its own `CapabilityReport` with `.ok` and `.issues`. |
| `Issue` | `.code`, `.member`, and `.message` describe the failure. `.call` identifies the failing call shape when available. `.cause` carries the original exception when available. |

### Issue codes

| Code | Meaning |
| --- | --- |
| `missing_attribute` | Looking up the member raised `AttributeError`. |
| `not_callable` | The member exists and calling it was required, but its value is non-callable. |
| `lookup_error` | Attribute lookup raised another exception. Inspect `.cause` for details. |
| `incompatible_signature` | The callable's signature rejected the requested positional or keyword arguments. |
| `signature_unavailable` | The callable exists, but inspecting or binding its signature failed. This fails an explicit `Call` requirement. |

### What validation observes

Attribute checks use ordinary Python lookup. That supports dynamic members and can execute properties, descriptors, and `__getattr__`. Call checks bind the specified arguments against the exposed signature without invoking the callable. An explicit decorator signature takes precedence, and a generic `*args, **kwargs` wrapper exposes the wrapped signature. Use type checking for annotations and tests for behavior such as how `overwrite` handles an existing key.

Reports and `ValidationError` can cross worker-process boundaries. In a pickled copy, `.cause` carries a summary of the original exception's type and message. The original exception is available in the process that ran the check.

## Upgrade from 0.1.x

Version 0.2.0 raises the Python minimum to 3.11. It uses `typing_extensions` for protocol introspection on Python 3.11 and 3.12, and the standard library on Python 3.13 and newer.

The legacy helpers still answer presence-only questions. `has_abc_attrs()` accepts a `collections.abc` class, a corresponding `typing` alias, or the exact name as a string. `has_attrs()` accepts an iterable of attribute names. Named helpers such as `has_mapping_attrs()` use the package's predefined checklists.

```python
from collections.abc import Mapping

from hasattrs import check, has_abc_attrs, has_attrs, has_hashable_attrs, has_mapping_attrs

assert has_attrs({}, ("get", "items"))
assert has_abc_attrs({}, Mapping)
assert has_abc_attrs({}, "Mapping")
assert has_mapping_attrs({})

# A list exposes __hash__ with the value None.
assert has_hashable_attrs([])
assert not check([], methods=("__hash__",)).ok
```

For the deprecated `has_byte_string_attrs()`, `has_sequence_attrs()` uses the same checklist.

## Development

```sh
uv sync --locked
make check
```

The CI matrix covers Python 3.11–3.15 on Linux, macOS, and Windows. For contributor and release instructions, see the [contributing guide](https://github.com/eddiethedean/hasattrs/blob/main/CONTRIBUTING.md). For version history, see the [changelog](https://github.com/eddiethedean/hasattrs/blob/main/CHANGELOG.md).

Maintained by Odos Matthews and released under the [MIT license](https://github.com/eddiethedean/hasattrs/blob/main/LICENSE.md).
