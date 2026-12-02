# Contributing to hasattrs

Open a GitHub issue for a bug or feature request. For a bug, include a small example, your Python version, and the behavior you expected. For a feature, describe the runtime contract or integration you need to check.

## Development

Install Python 3.11 or newer and [uv](https://docs.astral.sh/uv/), then create the locked development environment.

```sh
uv sync --locked
```

| Command | Purpose |
| --- | --- |
| `make check` | Run lint, format checks, mypy, and pytest. |
| `make test` | Run pytest with coverage on the selected interpreter. |
| `make test-all` | Run pytest on Python 3.11 through 3.15. |
| `make format` | Fix lint and import issues, then format Python files with Ruff. |
| `make pre-commit-install` | Install the Git hooks. |
| `make pre-commit` | Run hooks against all tracked files. |

The Make targets use `uv run --locked`. On systems without Make, run `uv run --locked ruff check .`, `uv run --locked ruff format --check .`, `uv run --locked mypy`, and `uv run --locked pytest` directly.

Keep new annotations compatible with Python 3.11. Add tests for changed behavior and update the README or changelog when the public API changes. Preserve the presence-based behavior of the legacy helpers when working on the diagnostic API.

Submit a pull request from a branch based on `main`. Include the reason for the change and the checks you ran. Contributions are licensed under the [MIT license](LICENSE.md).

## Release

Update the version in `hasattrs/_version.py` and record release notes in `CHANGELOG.md`. Build the wheel and source distribution, then verify installation and smoke-test both artifacts.

```sh
make build
HASATTRS_RELEASE_TAG=v0.2.0 make verify-dist
```

Run **Tests** with **build-release** selected on the commit you intend to tag. This runs lint, the Python test matrix, and installation checks, then stores the verified distributions in GitHub Actions.

Run **Publish to TestPyPI** manually to rehearse on TestPyPI. When ready to publish to PyPI, push a tag matching `v*.*.*`, such as `v0.2.0`, on a commit containing `.github/workflows/release.yml`. The tag must match the package version. The workflow publishes through the `pypi` GitHub environment and its Trusted Publisher after tests, lint, and distribution checks pass.
