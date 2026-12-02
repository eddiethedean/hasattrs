"""Check a distribution installed into a clean virtual environment with Python -I."""

import sys
from importlib.metadata import metadata, version
from importlib.resources import files
from typing import Protocol

from hasattrs import Call, IssueCode, Requirements, __version__, check, require


class Reader(Protocol):
    def get(self, key: str, /) -> str | None: ...


def main(expected_tag: str = "") -> None:
    assert __version__ == version("hasattrs")
    if expected_tag:
        assert expected_tag == f"v{__version__}", "Release tag and distribution version differ"
    package = metadata("hasattrs")
    assert package["Requires-Python"] == ">=3.11"
    assert package["License-Expression"] == "MIT"
    assert "LICENSE.md" in package.get_all("License-File", [])
    assert files("hasattrs").joinpath("py.typed").is_file()

    contract = Requirements.from_protocol(Reader, calls=(Call("get", positional=1),))
    reader: dict[str, str] = {}
    report = require(reader, contract, capabilities={"batch": Requirements(methods="get_many")})
    assert report.ok
    assert not report.capabilities["batch"].ok
    assert check(reader, calls=(Call("get", keywords="key"),)).issues[0].code is (
        IssueCode.INCOMPATIBLE_SIGNATURE
    )


if __name__ == "__main__":
    main(*sys.argv[1:])
