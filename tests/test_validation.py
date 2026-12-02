"""Exercise the public runtime validation API."""

import inspect
import pickle
import sys
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from dataclasses import FrozenInstanceError
from functools import wraps
from multiprocessing import get_context
from typing import TYPE_CHECKING, Protocol

import pytest

from hasattrs import Call, IssueCode, Requirements, ValidationError, check, require

if TYPE_CHECKING:
    from pathlib import Path


def test_required_failures_are_aggregated() -> None:
    failure = RuntimeError("connection has not opened")

    class Plugin:
        read = None

        @property
        def connection(self) -> object:
            raise failure

    with pytest.raises(ValidationError) as caught:
        require(Plugin(), attrs=("version", "connection"), methods=("read",))

    error = caught.value
    assert not error.report.ok
    assert [(issue.member, issue.code) for issue in error.report.issues] == [
        ("version", IssueCode.MISSING_ATTRIBUTE),
        ("connection", IssueCode.LOOKUP_ERROR),
        ("read", IssueCode.NOT_CALLABLE),
    ]
    assert error.report.issues[1].cause is failure
    assert "Plugin failed runtime validation" in str(error)
    assert "Missing 'version'" in str(error)
    assert "Looking up 'connection' raised RuntimeError" in str(error)
    assert "'read' is not callable" in str(error)


def test_inline_and_reusable_requirements_are_combined() -> None:
    class Plugin:
        active = False
        version = None

        def read(self) -> None:
            raise AssertionError("validation must not invoke methods")

    report = check(
        Plugin(), Requirements(attrs=("version", "read")), attrs="active", methods="read"
    )
    assert report.ok
    assert report.issues == ()


def test_optional_capabilities_report_missing_members_and_leave_plugin_eligible() -> None:
    report = require(
        {},
        methods=("get",),
        capabilities={
            "listing": Requirements(methods=("keys", "values")),
            "batch": Requirements(methods=("read_many",)),
        },
    )

    assert report.ok
    assert report.capabilities["listing"].ok
    batch = report.capabilities["batch"]
    assert not batch.ok
    assert batch.issues[0].member == "read_many"
    assert batch.issues[0].code is IssueCode.MISSING_ATTRIBUTE
    with pytest.raises(TypeError):
        report.capabilities["write"] = batch  # type: ignore[index]


def test_failed_required_check_still_reports_optional_capabilities() -> None:
    with pytest.raises(ValidationError) as caught:
        require({}, methods="read", capabilities={"listing": Requirements(methods="keys")})

    assert caught.value.report.capabilities["listing"].ok


def test_dynamic_members_are_looked_up_once_per_check() -> None:
    class Plugin:
        def __init__(self) -> None:
            self.lookups: Counter[str] = Counter()

        def __getattr__(self, name: str) -> object:
            self.lookups[name] += 1
            if name == "read":
                return lambda key: key
            raise AttributeError(name)

    plugin = Plugin()
    read = Call("read", positional=1)
    report = check(
        plugin,
        attrs=("read", "write"),
        methods=("read", "write"),
        calls=(read, read, Call("write", positional=1)),
        capabilities={"reading": Requirements(calls=(read,))},
    )

    assert not report.ok
    assert [issue.member for issue in report.issues] == ["write"]
    assert report.capabilities["reading"].ok
    assert plugin.lookups == {"read": 1, "write": 1}
    assert check(plugin, calls=(read,)).ok
    assert plugin.lookups["read"] == 2


def test_interruption_is_propagated() -> None:
    class Plugin:
        @property
        def member(self) -> object:
            raise KeyboardInterrupt

    with pytest.raises(KeyboardInterrupt):
        check(Plugin(), attrs="member")


@pytest.mark.parametrize(
    ("positionals", "keywords", "ok"),
    [
        (2, ("ttl",), True),
        (1, ("value", "ttl"), True),
        (1, ("value",), False),
        (0, ("key", "value", "ttl"), False),
        (2, ("ttl", "value"), False),
        (3, (), False),
        (2, ("ttl", "unknown"), False),
    ],
)
def test_bound_call_shapes(positionals: int, keywords: tuple[str, ...], ok: bool) -> None:
    class Plugin:
        def write(self, key: str, /, value: bytes, *, ttl: int) -> None:
            raise AssertionError("validation must not invoke methods")

    call = Call("write", positional=positionals, keywords=keywords)
    report = check(Plugin(), calls=(call,))

    assert report.ok is ok
    if not ok:
        (issue,) = report.issues
        assert issue.code is IssueCode.INCOMPATIBLE_SIGNATURE
        assert issue.call is call
        assert isinstance(issue.cause, TypeError)


def test_decorated_methods_use_explicit_outer_parameters() -> None:
    def accepts_overwrite(self: object, key: str, value: bytes, *, overwrite: bool) -> None:
        raise AssertionError("validation must not invoke methods")

    def plain(self: object, key: str, value: bytes) -> None:
        raise AssertionError("validation must not invoke methods")

    class Plugin:
        @wraps(accepts_overwrite)
        def narrower(self, key: str, value: bytes) -> None:
            raise AssertionError("validation must not invoke methods")

        @wraps(plain)
        def wider(self, key: str, value: bytes, *, overwrite: bool) -> None:
            raise AssertionError("validation must not invoke methods")

    narrower = Call("narrower", positional=2, keywords="overwrite")
    wider = Call("wider", positional=2, keywords="overwrite")
    (issue,) = check(Plugin(), calls=(narrower, wider)).issues
    assert issue.code is IssueCode.INCOMPATIBLE_SIGNATURE
    assert issue.call is narrower


def test_generic_forwarding_decorator_uses_the_wrapped_signature() -> None:
    def original(self: object, key: str, *, overwrite: bool) -> None:
        raise AssertionError("validation must not invoke methods")

    class Plugin:
        @wraps(original)
        def write(self, *args: object, **kwargs: object) -> None:
            raise AssertionError("validation must not invoke methods")

    assert check(Plugin(), calls=(Call("write", positional=1, keywords="overwrite"),)).ok
    assert not check(Plugin(), calls=(Call("write", positional=1),)).ok


def test_multiple_expected_shapes_for_the_same_member() -> None:
    class Plugin:
        def write(self, *args: object, ttl: int = 60) -> None:
            raise AssertionError("validation must not invoke methods")

    extra_keyword = Call("write", keywords="unexpected")
    report = check(
        Plugin(),
        calls=(
            Call("write"),
            Call("write", positional=3, keywords="ttl"),
            extra_keyword,
            extra_keyword,
        ),
    )

    (issue,) = report.issues
    assert issue.call is extra_keyword


@pytest.mark.skipif(sys.version_info < (3, 14), reason="exercises deferred annotations")
def test_call_shapes_work_with_type_checking_only_annotations() -> None:
    class Plugin:
        def write(self, path: Path) -> None:
            raise AssertionError("validation must not invoke methods")

    assert check(Plugin(), calls=(Call("write", positional=1),)).ok


def test_positional_only_keyword_names_can_go_to_var_keyword() -> None:
    class Plugin:
        def optional(self, key: int = 0, /, **values: int) -> None:
            raise AssertionError("validation must not invoke methods")

        def required(self, key: int, /, **values: int) -> None:
            raise AssertionError("validation must not invoke methods")

    missing_positional = Call("required", keywords="key")
    report = check(
        Plugin(),
        calls=(
            Call("optional", keywords="key"),
            Call("required", positional=1, keywords="key"),
            missing_positional,
        ),
    )

    (issue,) = report.issues
    assert issue.call is missing_positional


def test_unavailable_signature_distinguishes_introspection_from_callability() -> None:
    failure = ValueError("signature metadata is unavailable")

    class CallableWithoutSignature:
        @property
        def __signature__(self) -> inspect.Signature:
            raise failure

        def __call__(self) -> None:
            raise AssertionError("validation must not invoke the callable")

    class Plugin:
        read = CallableWithoutSignature()

    plugin = Plugin()
    assert check(plugin, methods="read").ok
    with pytest.raises(ValidationError) as caught:
        require(plugin, calls=(Call("read"),))
    (issue,) = caught.value.report.issues
    assert issue.code is IssueCode.SIGNATURE_UNAVAILABLE
    assert issue.cause is failure


def test_optional_signature_binding_error_is_reported() -> None:
    failure = ValueError("custom signature metadata is incomplete")

    class CustomSignature(inspect.Signature):
        def bind(self, /, *args: object, **kwargs: object) -> inspect.BoundArguments:
            raise failure

    class CallableWithSignature:
        __signature__ = CustomSignature()

        def __call__(self) -> None:
            raise AssertionError("validation must not invoke methods")

    class Plugin:
        batch = CallableWithSignature()

    call = Call("batch")
    report = require(Plugin(), capabilities={"batch": Requirements(calls=(call,))})
    assert report.ok
    assert not report.capabilities["batch"].ok
    (issue,) = report.capabilities["batch"].issues
    assert issue.code is IssueCode.SIGNATURE_UNAVAILABLE
    assert issue.cause is failure
    assert issue.call is call


def _validate_in_worker() -> None:
    class PluginFailure(Exception):
        pass

    class Plugin:
        @property
        def read(self) -> object:
            raise PluginFailure("adapter unavailable")

    require(Plugin(), methods="read", capabilities={"batch": Requirements(methods="read_many")})


def test_worker_validation_error_preserves_the_report() -> None:
    with (
        ProcessPoolExecutor(max_workers=1, mp_context=get_context("spawn")) as executor,
        pytest.raises(ValidationError, match="Plugin failed runtime validation") as caught,
    ):
        executor.submit(_validate_in_worker).result(timeout=20)

    restored = pickle.loads(pickle.dumps(caught.value)).report
    (issue,) = restored.issues
    assert issue.code is IssueCode.LOOKUP_ERROR
    assert str(issue.cause) == "_validate_in_worker.<locals>.PluginFailure: adapter unavailable"
    (optional_issue,) = restored.capabilities["batch"].issues
    assert optional_issue.code is IssueCode.MISSING_ATTRIBUTE


def test_overlapping_capabilities_reuse_signature_inspection() -> None:
    class CallableWithSignature:
        inspections = 0

        @property
        def __signature__(self) -> inspect.Signature:
            self.inspections += 1
            return inspect.Signature()

        def __call__(self) -> None:
            raise AssertionError("validation must not invoke the callable")

    class Plugin:
        read = CallableWithSignature()

    report = require(
        Plugin(),
        calls=(Call("read"),),
        capabilities={"reading": Requirements(calls=(Call("read"),))},
    )

    assert report.capabilities["reading"].ok
    assert Plugin.read.inspections == 1


def test_protocol_requirements_include_inherited_methods_and_data_attributes() -> None:
    class Readable(Protocol):
        def read(self, key: str) -> bytes: ...

    class Storage(Readable, Protocol):
        namespace: str

    requirements = Requirements.from_protocol(Storage, methods="read")
    assert requirements.attrs == ("namespace", "read")

    class Plugin:
        read = None

    report = check(Plugin(), requirements)
    assert [(issue.member, issue.code) for issue in report.issues] == [
        ("namespace", IssueCode.MISSING_ATTRIBUTE),
        ("read", IssueCode.NOT_CALLABLE),
    ]


def test_protocol_requirements_reject_a_concrete_class() -> None:
    with pytest.raises(TypeError):
        Requirements.from_protocol(dict)


@pytest.mark.skipif(sys.version_info >= (3, 13), reason="exercises the runtime backport")
def test_requirements_accept_typing_extensions_protocols() -> None:
    from typing_extensions import Protocol as BackportedProtocol

    class Storage(BackportedProtocol):
        namespace: str

    assert Requirements.from_protocol(Storage).attrs == ("namespace",)


def test_requirements_snapshot_iterable_input() -> None:
    methods = ["write"]
    keywords = ["ttl"]
    call = Call("write", keywords=keywords)
    requirements = Requirements(methods=methods, calls=iter((call,)))
    methods.append("read")
    keywords.append("value")

    assert requirements.methods == ("write",)
    assert requirements.calls[0].keywords == ("ttl",)
    with pytest.raises(FrozenInstanceError):
        requirements.methods = ()  # type: ignore[misc]


@pytest.mark.parametrize(
    ("kwargs", "error"),
    [
        ({"positional": -1}, ValueError),
        ({"positional": 2.5}, TypeError),
        ({"keywords": ("ttl", "ttl")}, ValueError),
    ],
)
def test_invalid_call_specifications_fail_early(
    kwargs: dict[str, object], error: type[Exception]
) -> None:
    with pytest.raises(error):
        Call("write", **kwargs)  # type: ignore[arg-type]
