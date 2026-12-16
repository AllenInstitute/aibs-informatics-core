# Developer Guide

This guide provides information for developers who want to contribute to the AIBS Informatics Core library.

## Development Setup

### Prerequisites

- Python 3.11 or higher
- Git
- Make (optional, but recommended)

### Clone the Repository

```bash
git clone https://github.com/AllenInstitute/aibs-informatics-core.git
cd aibs-informatics-core
```

### Install Dependencies

Using make:

```bash
make install
```

Using uv directly:

```bash
uv sync --group dev
```

## Running Tests

```bash
# Run all tests
make test

# Run tests with coverage
make test coverage-server

# Run specific test file
pytest test/aibs_informatics_core/test_collections.py
```

## Code Quality

### Linting

```bash
# Run ruff linter
make lint

# Auto-fix linting issues
make format
```

### Type Checking

```bash
# Run mypy type checker
make lint-mypy
```

## Building Documentation

```bash
# Serve documentation locally
make docs-serve

# Build documentation
make docs-build
```

### Versioned documentation

The published site keeps one entry per minor release alongside a `dev` build, using [mike](https://github.com/jimporter/mike). The version selector in the site header switches between them.

| URL | Contents |
| --- | --- |
| `/` | Redirect to `latest/` |
| `latest/` | The newest release (an alias for the highest `X.Y`) |
| `X.Y/` | Built from that minor version's most recent release tag |
| `dev/` | Built from the tip of `main` |

Publishing is automatic:

- Pushes to `main` redeploy `dev` (`.github/workflows/publish_docs.yml`).
- A release redeploys its `X.Y` version (the `publish-docs` job in `.github/workflows/release.yml`).
  It builds from the release tag, so published docs match the released code.
  Patch releases refresh their minor version rather than adding an entry.
  Only the newest patch of a minor deploys its docs, and only the highest release moves the `latest` alias.

To preview or publish by hand:

```bash
# Serve every published version, with the version selector
make docs-serve-versions

# List published versions
make docs-versions

# Commit to gh-pages without pushing; add DOCS_PUSH=true to publish
make docs-deploy-dev
make docs-deploy-release DOCS_VERSION=1.1
```

## Releasing

A release takes two GitHub Actions workflows: **Bump Version** tags a new version, and **Release** builds and publishes it from that tag.

### Cutting a release

1. In the **Actions** tab, select **Bump Version** and click **Run workflow** on `main`.
   For a patch on an older minor version, run it on a `release/X.Y.x` branch instead.
   Any other branch is refused.

    | Input | Description | Default |
    | --- | --- | --- |
    | `part` | Semver part to bump (`major`, `minor`, `patch`) | `patch` |
    | `dry-run` | If `true`, bumps the version locally and pushes nothing, so nothing is released | `true` |

2. With `dry-run=false`, it commits the bump and pushes it together with the new `vX.Y.Z` tag in one atomic push.
   If the branch moved in the meantime, neither is pushed; run it again.
   The push uses a short-lived token from the `AllenInstitute Package Release Bot` GitHub App, which is what lets the tag start Release and lets the push bypass the rulesets on `main` and `v*` tags.
   The app's client ID and private key are the `PACKAGE_RELEASE_BOT_CLIENT_ID` variable and `PACKAGE_RELEASE_BOT_PRIVATE_KEY` secret of the repository's `release` environment, which only `main` and `release/*` can use.
3. The tag push starts **Release** (`.github/workflows/release.yml`) on that tag.
   Its jobs:
    1. **Build distribution** builds the sdist and wheel once with `uv build` from the tag.
       It fails unless they are exactly one `aibs_informatics_core` wheel and one sdist of the tag's version.
    2. **Create GitHub Release** attaches that build to a GitHub release with auto-generated notes.
       Only the highest version is marked as GitHub's latest release.
    3. Then, independently of each other:
        - **Publish to PyPI** uploads the files attached to the GitHub release, when the repository variable `PUBLISH_TO_PYPI` is `true`.
        - **Publish versioned docs** deploys the docs for the release's minor version when it is the newest patch of that minor, and moves the `latest` docs alias when it is the highest version.
        - **Move the latest tag** calls **Tag Latest** to point the `latest` git tag at the release, when it is the highest version.

A patch on an older minor version still gets its GitHub release, its `X.Y` docs and its PyPI upload, but it leaves every `latest` marker where it is.

### Re-running a release

Every **Release** job is safe to repeat, so the fix for a failed job is to run it again.
Use **Re-run failed jobs** on the run, or run **Release** by hand with **Use workflow from** set to the tag (Tags, then `vX.Y.Z`).
It refuses to run from a branch.
A re-run uses the tag's own copy of the workflows, so it fixes transient failures but not bugs in the workflow itself.
For the same reason, this only works for tags cut after this workflow was added.

Each `latest` marker (GitHub's latest release, the `latest` docs alias and the `latest` git tag) is checked against the repository's tags right before it moves.
Re-running an old release after a newer one therefore never moves anything backwards.

### Publishing to PyPI

Releases publish to PyPI as [`aibs-informatics-core`](https://pypi.org/p/aibs-informatics-core) through [trusted publishing](https://docs.pypi.org/trusted-publishers/), which uses OIDC instead of an API token.
The trusted publisher on PyPI names the workflow `release.yml` and the environment `pypi`, so neither may be renamed.
The `pypi` environment must allow deployments from tags matching `v*`, because the upload runs on the tag.

The upload is skipped unless the repository variable `PUBLISH_TO_PYPI` (**Settings → Secrets and variables → Actions → Variables**) is `true`.
PyPI accepts a re-upload of an identical file, so retrying a partial upload is safe.
PyPI rejects different bytes under a file name it has seen, even after a deletion, so a published version cannot be replaced; publish a new patch instead.

### Moving the `latest` tag

The **Tag Latest** workflow (`.github/workflows/tag_latest.yml`) points the `latest` git tag at an existing release tag.
**Release** calls it for the highest version.
Run it by hand, with `version` set to a release tag such as `v1.2.3`, to retag a release or roll `latest` back.

### Bumping the version locally

```bash
make install-release
source .venv/bin/activate

# Preview the bump
bump-my-version bump patch --dry-run --verbose
```

## Contributing

1. Fork the repository
2. Create a feature branch (`git checkout -b feature/my-feature`)
3. Make your changes
4. Run tests and linting
5. Commit your changes (`git commit -am 'Add my feature'`)
6. Push to the branch (`git push origin feature/my-feature`)
7. Create a Pull Request

Please see [CONTRIBUTING.md](https://github.com/AllenInstitute/aibs-informatics-core/blob/main/CONTRIBUTING.md) for detailed guidelines.

## Code Style

- Follow PEP 8 guidelines
- Use type hints for all function signatures
- Write docstrings in Google style format
- Keep functions focused and small
- Write tests for new functionality
