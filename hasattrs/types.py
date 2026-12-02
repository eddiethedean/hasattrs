"""Type definitions and mappings for collections.abc types.

This module provides enums and mappings between abstract base classes
from collections.abc and typing modules to their corresponding attribute sets.
"""

import typing
import warnings
from collections import abc
from enum import Enum

from hasattrs.attributes import (
    ASYNC_GENERATOR,
    ASYNC_ITERABLE,
    ASYNC_ITERATOR,
    AWAITABLE,
    BYTE_STRING,
    CALLABLE,
    COLLECTION,
    CONTAINER,
    COROUTINE,
    GENERATOR,
    HASHABLE,
    ITEMS_VIEW,
    ITERABLE,
    ITERATOR,
    KEYS_VIEW,
    MAPPING,
    MAPPING_VIEW,
    MUTABLE_MAPPING,
    MUTABLE_SEQUENCE,
    MUTABLE_SET,
    REVERSIBLE,
    SEQUENCE,
    SET,
    SIZED,
    VALUES_VIEW,
)

with warnings.catch_warnings():
    warnings.simplefilter("ignore", DeprecationWarning)
    _abc_byte_string = getattr(abc, "ByteString", None)
    _typing_byte_string = getattr(typing, "ByteString", None)


class ABC(Enum):
    """Enum of collections.abc abstract base classes."""

    Container = abc.Container
    Hashable = abc.Hashable
    Iterable = abc.Iterable
    Iterator = abc.Iterator
    Reversible = abc.Reversible
    Generator = abc.Generator
    Sized = abc.Sized
    Callable = abc.Callable
    Collection = abc.Collection
    Sequence = abc.Sequence
    MutableSequence = abc.MutableSequence
    if _abc_byte_string is not None:
        ByteString = _abc_byte_string
    Set = abc.Set
    MutableSet = abc.MutableSet
    Mapping = abc.Mapping
    MutableMapping = abc.MutableMapping
    MappingView = abc.MappingView
    ItemsView = abc.ItemsView
    KeysView = abc.KeysView
    ValuesView = abc.ValuesView
    Awaitable = abc.Awaitable
    Coroutine = abc.Coroutine
    AsyncIterable = abc.AsyncIterable
    AsyncIterator = abc.AsyncIterator
    AsyncGenerator = abc.AsyncGenerator


class Typing(Enum):
    """Enum of typing module abstract base classes."""

    Container = typing.Container
    Hashable = typing.Hashable
    Iterable = typing.Iterable
    Iterator = typing.Iterator
    Reversible = typing.Reversible
    Generator = typing.Generator
    Sized = typing.Sized
    Callable = typing.Callable
    Collection = typing.Collection
    Sequence = typing.Sequence
    MutableSequence = typing.MutableSequence
    if _typing_byte_string is not None:
        ByteString = _typing_byte_string
    Set = typing.Set  # noqa: UP006 - preserve the legacy alias as a lookup key
    MutableSet = typing.MutableSet
    Mapping = typing.Mapping
    MutableMapping = typing.MutableMapping
    MappingView = typing.MappingView
    ItemsView = typing.ItemsView
    KeysView = typing.KeysView
    ValuesView = typing.ValuesView
    Awaitable = typing.Awaitable
    Coroutine = typing.Coroutine
    AsyncIterable = typing.AsyncIterable
    AsyncIterator = typing.AsyncIterator
    AsyncGenerator = typing.AsyncGenerator


_attrs_by_name = {
    "Container": CONTAINER,
    "Hashable": HASHABLE,
    "Iterable": ITERABLE,
    "Iterator": ITERATOR,
    "Reversible": REVERSIBLE,
    "Generator": GENERATOR,
    "Sized": SIZED,
    "Callable": CALLABLE,
    "Collection": COLLECTION,
    "Sequence": SEQUENCE,
    "MutableSequence": MUTABLE_SEQUENCE,
    "ByteString": BYTE_STRING,
    "Set": SET,
    "MutableSet": MUTABLE_SET,
    "Mapping": MAPPING,
    "MutableMapping": MUTABLE_MAPPING,
    "MappingView": MAPPING_VIEW,
    "ItemsView": ITEMS_VIEW,
    "KeysView": KEYS_VIEW,
    "ValuesView": VALUES_VIEW,
    "Awaitable": AWAITABLE,
    "Coroutine": COROUTINE,
    "AsyncIterable": ASYNC_ITERABLE,
    "AsyncIterator": ASYNC_ITERATOR,
    "AsyncGenerator": ASYNC_GENERATOR,
}

abc_attrs: dict[object, set[str]] = {}
for _name, _attrs in _attrs_by_name.items():
    for _enum in (ABC, Typing):
        if _member := _enum.__members__.get(_name):
            abc_attrs[_member.value] = _attrs
    abc_attrs[_name] = _attrs
