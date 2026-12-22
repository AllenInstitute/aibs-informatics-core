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
| `latest/` | The highest final release (an alias for its `X.Y`) |
| `X.Y/` | Built from that minor version's most recent final release tag |
| `dev/` | Built from the tip of `main` |

Publishing is automatic:

- Pushes to `main` redeploy `dev` (`.github/workflows/publish_docs.yml`).
- A final release redeploys its `X.Y` version (the `publish-docs` job in `.github/workflows/release.yml`).
  It builds from the release tag, so published docs match the released code.
  Patch releases refresh their minor version rather than adding an entry.
  Only the newest patch of a minor deploys its docs, and only the highest final release moves the `latest` alias.
  A pre-release deploys no docs (see [Pre-releases](#pre-releases)).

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
    | `part` | The part to bump. From a final release: `major`, `minor` or `patch`, or `premajor`, `preminor` or `prepatch` to start a pre-release of the next version. From a pre-release: `pre_n`, `pre_l` or `release`. See [Pre-releases](#pre-releases). | `patch` |
    | `version` | Optional exact new version, such as `1.2.0a1`, used instead of `part`. It must be `X.Y.Z`, or `X.Y.Z` followed by `a`, `b` or `rc` and a number. When it is set, `part` is ignored. | empty |
    | `dry-run` | If `true`, bumps the version locally and pushes nothing, so nothing is released | `true` |

    The **Work out the new version** step asks bump-my-version, with the `[tool.bumpversion]` settings in `pyproject.toml`, for the current version and for the version that `part` gives.
    Before anything changes, it refuses:

    - `major`, `minor` or `patch` when the current version is a pre-release, because the bump would skip that pre-release's final version (`1.2.0a1` to `1.2.1` would leave `1.2.0` unreleased).
    - `premajor`, `preminor` or `prepatch` when the current version is already a pre-release.
      Use `pre_n`, `pre_l` or `release`, or set `version`.
    - `pre_n`, `pre_l` or `release` when the current version is a final release, because there is no pre-release to move along (`pre_n` would write `1.1.0final2`).
      Start one with `premajor`, `preminor` or `prepatch`, or set `version`.
    - A version that is not `X.Y.Z` or `X.Y.Z{a|b|rc}N` with `N` of 1 or more, such as `1.2.0-alpha.1`.
    - A version that is not spelled the canonical PEP 440 way, such as `1.02.0` for `1.2.0`, so that the built files carry exactly the tag's version.
    - A version that is not newer than the current one under PEP 440 ordering, where `1.2.0a1` comes before `1.2.0`.
    - A version whose `v` tag already exists.
    - On a `release/X.Y.x` branch, a version outside the `X.Y` line, such as `0.12.0` on `release/0.11.x`.
      So `major`, `minor`, `premajor` and `preminor` are refused there, and the next minor or major version is bumped on `main`.
      `patch`, `prepatch` (`0.11.1` to `0.11.2a1`), `pre_n`, `pre_l` and `release` are still allowed.

    After bump-my-version commits and tags the bump, the **Bump version with bump-my-version** step fails unless the tag it created is exactly `v` followed by the new version.

2. With `dry-run=false`, it commits the bump and pushes it together with the new `vX.Y.Z` tag (`vX.Y.Z{a|b|rc}N` for a pre-release) in one atomic push.
   If the branch moved in the meantime, neither is pushed; run it again.
   The push uses a short-lived token from the `AllenInstitute Package Release Bot` GitHub App, which is what lets the tag start Release and lets the push bypass the rulesets on `main` and `v*` tags.
   The app's client ID and private key are the `PACKAGE_RELEASE_BOT_CLIENT_ID` variable and `PACKAGE_RELEASE_BOT_PRIVATE_KEY` secret of the repository's `release` environment, which only `main` and `release/*` can use.
3. The tag push starts **Release** (`.github/workflows/release.yml`) on that tag.
   Its jobs:
    1. **Build distribution** builds the sdist and wheel once with `uv build` from the tag.
       It fails unless they are exactly one `aibs_informatics_core` wheel and one sdist of the tag's version.
    2. **Create GitHub Release** attaches that build to a GitHub release with auto-generated notes.
       Only the highest final release is marked as GitHub's latest release.
    3. Then, independently of each other:
        - **Publish to PyPI** uploads the files attached to the GitHub release, when the repository variable `PUBLISH_TO_PYPI` is `true`.
        - **Publish versioned docs** deploys the docs for the release's minor version when it is the newest patch of that minor, and moves the `latest` docs alias when it is the highest final release.
        - **Move the latest tag** calls **Tag Latest** to point the `latest` git tag at the release, when it is the highest final release.

       A pre-release skips **Publish versioned docs** and **Move the latest tag**.

A patch on an older minor version still gets its GitHub release, its `X.Y` docs and its PyPI upload, but it leaves every `latest` marker where it is.

### Pre-releases

A pre-release is an early build of the next version for people to test before the final release.
Its version is the [PEP 440](https://peps.python.org/pep-0440/) form `X.Y.Z{a|b|rc}N`: `a` for alpha, `b` for beta or `rc` for release candidate, then a number from 1, such as `1.2.0a1`.
A pre-release names the final version it comes before, so an early `1.2.0` is `1.2.0a1`.
PEP 440 puts `1.1.0a1` before `1.1.0`, so **Bump Version** refuses it after `1.1.0` as not newer.
pip and uv skip pre-releases unless asked for one, so a plain install keeps getting the highest final release (see [Getting Started](../user-guide/getting-started.md#pre-releases)).

To cut the first pre-release of `1.2.0` while `main` is at `1.1.0`:

1. Run **Bump Version** on `main` with `part=preminor` and `dry-run=true`.
   `premajor` and `prepatch` work the same way for the next major or patch version.
   Alternatively, leave `part` alone and set `version=1.2.0a1`.
2. Check that the run summary says `Dry run: would tag and push v1.2.0a1. Nothing was pushed.`, followed by a note that `v1.2.0a1` is a pre-release.
3. Run it again with `dry-run=false`.
   **Release** then runs on the `v1.2.0a1` tag.

To move to the next pre-release, run **Bump Version** again, with a dry run first each time:

- `part=pre_n` raises the number: `1.2.0a1` becomes `1.2.0a2`.
- `part=pre_l` moves to the next phase, from `a` to `b` to `rc`, and resets the number to 1: `1.2.0a2` becomes `1.2.0b1`.
  From an `rc`, `pre_l` gives the final release, as `release` does.
- `version` jumps to any later pre-release, such as `version=1.2.0rc1` from `1.2.0a2`.

To promote the pre-release to a final release, run **Bump Version** with `part=release`.
From `1.2.0rc1` (or any other `1.2.0` pre-release) it gives `1.2.0`, which is released like any other final release.

**Release** treats a pre-release tag differently from a final release tag:

- **Create GitHub Release** marks its GitHub release as a pre-release and never marks it as GitHub's latest release.
- **Publish to PyPI** uploads it like any other release, when `PUBLISH_TO_PYPI` is `true`.
- **Move the latest tag** does not run, so the `latest` git tag stays where it is.
  **Tag Latest** also refuses a pre-release tag when run by hand.
- **Publish versioned docs** does not run, so there are no `X.Y` or `latest` docs for it, because `X.Y/` belongs to the final release.
  For a pre-release cut from `main`, the `dev` docs that `publish_docs.yml` builds from `main` already show the code it was cut from.

Every `latest` marker (the `latest` git tag, GitHub's latest release and the `latest` docs alias) follows the highest final release.
The `rank-release` action never ranks a pre-release highest and leaves pre-release tags out of the ranking.
So `1.1.0` stays `latest` while `1.2.0a1` and `1.2.0rc1` are out, and a patch such as `1.1.1`, cut from a `release/1.1.x` branch, still moves `latest` until `1.2.0` is released.

On a `release/X.Y.x` branch, GitHub runs that branch's copy of **Bump Version**.
A tag pushed from that branch runs the tagged commit's copies of **Release** and **Tag Latest**.
The pre-release parts and the checks above are there only if the branch has the versions of these workflows, the `Makefile` and `pyproject.toml` that added them.

Before you tag a release from such a branch, bring these changes over from `main` in a commit on the branch:

- The workflow files `bump_version.yml`, `release.yml` and `tag_latest.yml` in `.github/workflows/`.
  **Release** calls `tag_latest.yml` from the tagged commit, so a tag without that file fails **Release** before any job starts.
- The `DOCS_LATEST` variable and the `docs-deploy-release` target in the `Makefile`.
  The `v1.1.0` `Makefile` ignores `DOCS_LATEST=false`, so releasing `1.1.1` after `1.2.0` would move the `latest` docs alias back to `1.1`.
- The `parse` and `serialize` settings in `[tool.bumpversion]` and the `[tool.bumpversion.parts.pre_l]` and `[tool.bumpversion.parts.pre_n]` tables in `pyproject.toml`.
  Without them, bump-my-version writes and tags `1.1.1` when asked for a pre-release such as `1.1.1rc1`, so **Bump Version** fails at its tag check before anything is pushed.
  A final release such as `1.1.1` still works.
  Keep the branch's own `current_version`.

### Re-running a release

Every **Release** job is safe to repeat, so the fix for a failed job is to run it again.
Use **Re-run failed jobs** on the run, or run **Release** by hand with **Use workflow from** set to the tag (Tags, then `vX.Y.Z` or `vX.Y.Z{a|b|rc}N`).
It refuses to run from a branch.
A re-run uses the tag's own copy of the workflows, so it fixes transient failures but not bugs in the workflow itself.
For the same reason, this only works for tags cut after this workflow was added.

Each `latest` marker (GitHub's latest release, the `latest` docs alias and the `latest` git tag) is checked against the repository's final release tags right before it moves.
Re-running an old release after a newer one therefore never moves anything backwards, and re-running a pre-release never moves a `latest` marker.

### Changing the release workflows

The decisions the release workflows make come from shared actions in [`AllenInstitute/aibs-informatics-github-actions`](https://github.com/AllenInstitute/aibs-informatics-github-actions/tree/main/python-release), not from the workflow files.
They include the checks on the version Bump Version bumps to, what a release tag means, how tags rank, and whether a release or a build is complete.
The workflows here fetch the inputs, call those actions, and act on their outputs.
The actions, their logic and its tests live in that repository, along with what a calling repository needs.

Each workflow pins the actions to a commit, with the version in a comment after it.
To pick up a new version, change the commit in every `uses:` line that names `aibs-informatics-github-actions`.
The PyPI upload, the `release` and `pypi` environments and the app-token push stay in these workflows, because PyPI does not accept a shared (reusable) workflow as a trusted publisher.

### Publishing to PyPI

Releases publish to PyPI as [`aibs-informatics-core`](https://pypi.org/p/aibs-informatics-core) through [trusted publishing](https://docs.pypi.org/trusted-publishers/), which uses OIDC instead of an API token.
The trusted publisher on PyPI names the workflow `release.yml` and the environment `pypi`, so neither may be renamed.
The `pypi` environment must allow deployments from tags matching `v*`, because the upload runs on the tag.

The upload is skipped unless the repository variable `PUBLISH_TO_PYPI` (**Settings → Secrets and variables → Actions → Variables**) is `true`.
PyPI accepts a re-upload of an identical file, so retrying a partial upload is safe.
PyPI rejects different bytes under a file name it has seen, even after a deletion, so a published version cannot be replaced; publish a new patch instead.
For a pre-release, publish the next pre-release instead, for example with `part=pre_n`.
Pre-releases are uploaded too, and the `pypi` environment's `v*` rule covers their tags, but pip and uv never install one by default.

### Moving the `latest` tag

The **Tag Latest** workflow (`.github/workflows/tag_latest.yml`) points the `latest` git tag at an existing final release tag.
**Release** calls it for the highest final release.
Run it by hand, with `version` set to a final release tag such as `v1.2.3`, to retag a release or roll `latest` back.
It refuses a pre-release tag such as `v1.2.0a1`.

### Bumping the version locally

```bash
make install-release
source .venv/bin/activate

# Preview the bump
bump-my-version bump patch --dry-run --verbose

# Preview a pre-release
bump-my-version bump --new-version 1.2.0a1 --dry-run --verbose

# Show what each part gives from a version
bump-my-version show-bump 1.2.0a1
```

`bump-my-version` has none of the checks in **Bump Version**, and it has no `premajor`, `preminor`, `prepatch` or `release` parts.
From a final release, `pre_n` gives an invalid version such as `1.1.0final2`.
From a pre-release, `patch` skips its final release, so `1.2.0a1` becomes `1.2.1`.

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
