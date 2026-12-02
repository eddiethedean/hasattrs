"""Run the README's storage contract from the host and plugin author workflows."""

import pytest

from hasattrs import Call, IssueCode, Requirements, ValidationError, require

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


class BrokenStorage:
    read = None

    def write(self, key: str, value: bytes) -> None:
        pass


def test_host_can_load_plugin_and_use_individual_reads() -> None:
    plugin = MemoryStorage()
    report = require(plugin, STORAGE, capabilities=CAPABILITIES)

    assert not report.capabilities["batch"].ok
    plugin.write("one", b"1", ttl=60)
    assert plugin.read("one") == b"1"


def test_plugin_meets_storage_contract() -> None:
    assert require(MemoryStorage(), STORAGE).ok


def test_host_reports_both_reasons_it_cannot_load_a_plugin() -> None:
    with pytest.raises(ValidationError) as caught:
        require(BrokenStorage(), STORAGE, capabilities=CAPABILITIES)

    assert [(issue.member, issue.code) for issue in caught.value.report.issues] == [
        ("read", IssueCode.NOT_CALLABLE),
        ("write", IssueCode.INCOMPATIBLE_SIGNATURE),
    ]
