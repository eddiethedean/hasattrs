"""Validate the runtime interface of a plugin, adapter, or other object."""

import sys
from collections.abc import Callable, Iterable, Iterator, Mapping
from dataclasses import dataclass
from enum import StrEnum
from functools import cache, partial
from inspect import Parameter, Signature, signature
from types import MappingProxyType
from typing import Self

if sys.version_info >= (3, 14):
    from annotationlib import Format

if sys.version_info >= (3, 13):
    from typing import get_protocol_members
else:
    from typing_extensions import get_protocol_members


def _names(names: Iterable[str]) -> tuple[str, ...]:
    return (names,) if isinstance(names, str) else tuple(names)


@dataclass(frozen=True, slots=True, init=False)
class Call:
    """An expected call to a named member, described by its argument shape."""

    name: str
    positional: int
    keywords: tuple[str, ...]

    def __init__(self, name: str, *, positional: int = 0, keywords: Iterable[str] = ()) -> None:
        if not isinstance(positional, int):
            raise TypeError("positional must be an integer")
        if positional < 0:
            raise ValueError("positional must be nonnegative")
        keyword_names = _names(keywords)
        if len(keyword_names) != len(set(keyword_names)):
            raise ValueError("keyword names must be unique")
        object.__setattr__(self, "name", name)
        object.__setattr__(self, "positional", positional)
        object.__setattr__(self, "keywords", keyword_names)


@dataclass(frozen=True, slots=True, init=False)
class Requirements:
    """Reusable attribute, method, and call requirements for an object."""

    attrs: tuple[str, ...]
    methods: tuple[str, ...]
    calls: tuple[Call, ...]

    def __init__(
        self,
        *,
        attrs: Iterable[str] = (),
        methods: Iterable[str] = (),
        calls: Iterable[Call] = (),
    ) -> None:
        object.__setattr__(self, "attrs", _names(attrs))
        object.__setattr__(self, "methods", _names(methods))
        object.__setattr__(self, "calls", tuple(calls))

    @classmethod
    def from_protocol(
        cls,
        protocol: type[object],
        *,
        attrs: Iterable[str] = (),
        methods: Iterable[str] = (),
        calls: Iterable[Call] = (),
    ) -> Self:
        """Require the presence of a Protocol's declared and inherited members.

        Use ``methods`` and ``calls`` to require callability or a signature
        match for any member. The protocol can be an ordinary Protocol class
        or one marked with ``@runtime_checkable``.
        """
        return cls(
            attrs=(*sorted(get_protocol_members(protocol)), *_names(attrs)),
            methods=methods,
            calls=calls,
        )


class IssueCode(StrEnum):
    """Stable identifiers for validation failures."""

    MISSING_ATTRIBUTE = "missing_attribute"
    NOT_CALLABLE = "not_callable"
    LOOKUP_ERROR = "lookup_error"
    INCOMPATIBLE_SIGNATURE = "incompatible_signature"
    SIGNATURE_UNAVAILABLE = "signature_unavailable"


def _exception_text(error: Exception) -> str:
    try:
        return str(error)
    except Exception:
        return type(error).__qualname__


class _SerializedCause(RuntimeError):
    """Portable description of a plugin exception."""


@dataclass(frozen=True, slots=True)
class Issue:
    """A failed check, with the original exception where available."""

    member: str
    code: IssueCode
    message: str
    call: Call | None = None
    cause: Exception | None = None

    def __reduce__(self) -> tuple[object, tuple[object, ...]]:
        cause = self.cause
        if cause is not None and not isinstance(cause, _SerializedCause):
            # Plugin exceptions may contain state that cannot cross a process boundary.
            cause = _SerializedCause(f"{type(cause).__qualname__}: {_exception_text(cause)}")
        return type(self), (self.member, self.code, self.message, self.call, cause)


@dataclass(frozen=True, slots=True)
class CapabilityReport:
    """The result of checking one optional capability."""

    issues: tuple[Issue, ...]

    @property
    def ok(self) -> bool:
        """Whether all checks for this capability passed."""
        return not self.issues


@dataclass(frozen=True, slots=True)
class Report:
    """The result of checking an object's required and optional interfaces."""

    issues: tuple[Issue, ...]
    capabilities: Mapping[str, CapabilityReport]

    def __post_init__(self) -> None:
        object.__setattr__(self, "capabilities", MappingProxyType(dict(self.capabilities)))

    def __reduce__(self) -> tuple[object, tuple[object, ...]]:
        return type(self), (self.issues, dict(self.capabilities))

    @property
    def ok(self) -> bool:
        """Whether all required checks passed, regardless of optional capabilities."""
        return not self.issues


class ValidationError(TypeError):
    """An object failed one or more required checks."""

    def __init__(self, report: Report, *, name: str) -> None:
        self.report = report
        self._name = name
        details = "\n".join(f"- {issue.message}" for issue in report.issues)
        super().__init__(f"{name} failed runtime validation\n{details}")

    def __reduce__(self) -> tuple[object, tuple[object, ...], dict[str, object]]:
        return partial(type(self), name=self._name), (self.report,), self.__dict__


def check(
    obj: object,
    requirements: Requirements | None = None,
    *,
    attrs: Iterable[str] = (),
    methods: Iterable[str] = (),
    calls: Iterable[Call] = (),
    capabilities: Mapping[str, Requirements] | None = None,
) -> Report:
    """Check the object's required and optional members and collect all failures.

    The keyword requirements are added to any reusable ``requirements``.
    Ordinary attribute lookup supports dynamic members and can execute
    descriptors. A Call checks the signature without invoking the member.
    Failures are listed in the order the affected members were requested.
    """
    if requirements is None:
        requirements = Requirements(attrs=attrs, methods=methods, calls=calls)
    else:
        requirements = Requirements(
            attrs=(*requirements.attrs, *_names(attrs)),
            methods=(*requirements.methods, *_names(methods)),
            calls=(*requirements.calls, *calls),
        )

    @cache
    def lookup(member: str) -> tuple[object, Issue | None]:
        try:
            return getattr(obj, member), None
        except AttributeError as error:
            return None, Issue(
                member, IssueCode.MISSING_ATTRIBUTE, f"Missing {member!r}", cause=error
            )
        except Exception as error:
            return None, Issue(
                member,
                IssueCode.LOOKUP_ERROR,
                f"Looking up {member!r} raised {type(error).__name__}",
                cause=error,
            )

    signatures: dict[str, Signature | Exception] = {}
    groups = dict(capabilities) if capabilities is not None else {}
    issues = tuple(_issues_for(requirements, lookup, signatures))
    return Report(
        issues,
        {
            name: CapabilityReport(tuple(_issues_for(group, lookup, signatures)))
            for name, group in groups.items()
        },
    )


def require(
    obj: object,
    requirements: Requirements | None = None,
    *,
    attrs: Iterable[str] = (),
    methods: Iterable[str] = (),
    calls: Iterable[Call] = (),
    capabilities: Mapping[str, Requirements] | None = None,
) -> Report:
    """Return a report or raise one ValidationError for the required failures."""
    report = check(
        obj, requirements, attrs=attrs, methods=methods, calls=calls, capabilities=capabilities
    )
    if not report.ok:
        raise ValidationError(report, name=type(obj).__qualname__)
    return report


def _issues_for(
    requirements: Requirements,
    lookup: Callable[[str], tuple[object, Issue | None]],
    signatures: dict[str, Signature | Exception],
) -> Iterator[Issue]:
    calls_by_member: dict[str, list[Call]] = {}
    for call in dict.fromkeys(requirements.calls):
        calls_by_member.setdefault(call.name, []).append(call)
    method_names = set(requirements.methods) | calls_by_member.keys()
    for member in dict.fromkeys((*requirements.attrs, *requirements.methods, *calls_by_member)):
        value, issue = lookup(member)
        if issue is not None:
            yield issue
        elif member in method_names:
            if not callable(value):
                yield Issue(member, IssueCode.NOT_CALLABLE, f"{member!r} is not callable")
            elif member in calls_by_member:
                yield from _call_issues(member, value, calls_by_member[member], signatures)


def _call_signature(method: Callable[..., object], *, follow_wrapped: bool) -> Signature:
    if sys.version_info >= (3, 14):
        return signature(method, follow_wrapped=follow_wrapped, annotation_format=Format.STRING)
    return signature(method, follow_wrapped=follow_wrapped)


def _call_issues(
    member: str,
    method: Callable[..., object],
    calls: list[Call],
    signatures: dict[str, Signature | Exception],
) -> Iterator[Issue]:
    if member not in signatures:
        try:
            exposed = _call_signature(method, follow_wrapped=False)
            kinds = tuple(parameter.kind for parameter in exposed.parameters.values())
            if kinds == (Parameter.VAR_POSITIONAL, Parameter.VAR_KEYWORD) and hasattr(
                method, "__wrapped__"
            ):
                # A forwarding wrapper exposes the signature of the callable it wraps.
                exposed = _call_signature(method, follow_wrapped=True)
            signatures[member] = exposed
        except Exception as error:
            signatures[member] = error

    actual = signatures[member]
    if isinstance(actual, Exception):
        yield Issue(
            member,
            IssueCode.SIGNATURE_UNAVAILABLE,
            f"Could not inspect the signature of {member!r}",
            cause=actual,
        )
        return

    try:
        parameters = actual.parameters
        # Older Signature.bind versions can reject positional-only names in **kwargs.
        forwarded_keywords = set()
        if any(parameter.kind is Parameter.VAR_KEYWORD for parameter in parameters.values()):
            forwarded_keywords = {
                name
                for name, parameter in parameters.items()
                if parameter.kind is Parameter.POSITIONAL_ONLY
            }
    except Exception as error:
        yield Issue(
            member, IssueCode.SIGNATURE_UNAVAILABLE, f"Could not inspect {member!r}", cause=error
        )
        return
    for call in calls:
        keywords = dict.fromkeys(name for name in call.keywords if name not in forwarded_keywords)
        try:
            actual.bind(*(None,) * call.positional, **keywords)
        except TypeError as error:
            shape = f"{call.positional} positional argument(s)"
            if call.keywords:
                shape += f" and keywords {', '.join(call.keywords)}"
            yield Issue(
                member,
                IssueCode.INCOMPATIBLE_SIGNATURE,
                f"{member!r} cannot accept {shape} ({_exception_text(error)})",
                call=call,
                cause=error,
            )
        except Exception as error:
            yield Issue(
                member,
                IssueCode.SIGNATURE_UNAVAILABLE,
                f"Could not bind the signature of {member!r}",
                call=call,
                cause=error,
            )
