"""Tests for release_tools.py: `uv run pytest .github/scripts`, also run by `make test`."""

from __future__ import annotations

import json
import re
import subprocess
import tomllib
from pathlib import Path

import pytest
import release_tools
from release_tools import ReleaseError, Version

ORDERED = [
    "0.9.9",
    "1.0.0",
    "1.1.0",
    "1.2.0a1",
    "1.2.0a2",
    "1.2.0a10",
    "1.2.0b1",
    "1.2.0rc1",
    "1.2.0",
    "1.10.0",
    "2.0.0a1",
]


# --- Version ------------------------------------------------------------------------------


@pytest.mark.parametrize("text", ["0.0.0", "1.2.3", "10.20.30", "1.2.0a1", "1.2.0b2", "1.2.0rc10"])
def test_parse_round_trips(text):
    assert str(Version.parse(text)) == text


@pytest.mark.parametrize(
    "text",
    [
        "1.2",
        "1.2.3.4",
        "1.2.0-alpha.1",
        "1.2.0.a1",
        "1.2.0a",
        "1.2.0a0",
        "1.2.0alpha1",
        "1.2.0final2",
        "1.012.0a1",
        "01.2.0",
        "1.2.0rc01",
        "v1.2.0",
        " 1.2.0",
        "1.2.0\n",
    ],
)
def test_parse_refuses(text):
    with pytest.raises(ReleaseError, match="not X.Y.Z"):
        Version.parse(text)


def test_ordering_is_pep_440():
    assert sorted(Version.parse(v) for v in reversed(ORDERED)) == [
        Version.parse(v) for v in ORDERED
    ]


def test_ordering_matches_packaging():
    packaging_version = pytest.importorskip("packaging.version")
    expected = sorted(ORDERED, key=packaging_version.Version)
    assert [str(v) for v in sorted(map(Version.parse, ORDERED))] == expected
    for text in ORDERED:
        assert str(packaging_version.Version(text)) == text, "accepted versions must be canonical"


def test_accepted_versions_match_the_bumpversion_parse_pattern():
    """bump-my-version must be able to write every version next-version picks."""
    config = tomllib.loads((release_tools.ROOT / "pyproject.toml").read_text())["tool"][
        "bumpversion"
    ]
    pattern = re.compile(config["parse"])
    for text in ORDERED:
        assert pattern.search(text), text
    for text in ["1.2.0-alpha.1", "1.2.0final2", "1.2"]:
        assert not pattern.search(text), text


# --- Bump Version -------------------------------------------------------------------------


@pytest.mark.parametrize(
    "current, part, requested, expected",
    [
        ("1.1.0", "patch", "", "1.1.1"),
        ("1.1.0", "minor", "", "1.2.0"),
        ("1.1.0", "major", "", "2.0.0"),
        ("1.1.0", "premajor", "", "2.0.0a1"),
        ("1.1.0", "preminor", "", "1.2.0a1"),
        ("1.1.0", "prepatch", "", "1.1.1a1"),
        ("1.1.0", "patch", "1.2.0a1", "1.2.0a1"),
        ("1.2.0a1", "pre_n", "", "1.2.0a2"),
        ("1.2.0a2", "pre_l", "", "1.2.0b1"),
        ("1.2.0b3", "pre_l", "", "1.2.0rc1"),
        ("1.2.0rc2", "pre_l", "", "1.2.0"),
        ("1.2.0a2", "patch", "1.2.0rc1", "1.2.0rc1"),
        ("1.2.0rc1", "pre_n", "", "1.2.0rc2"),
        ("1.2.0rc1", "release", "", "1.2.0"),
        ("1.2.0a2", "release", "", "1.2.0"),
    ],
)
def test_choose_next_version(current, part, requested, expected):
    assert (
        str(release_tools.choose_next_version(Version.parse(current), part, requested, []))
        == expected
    )


@pytest.mark.parametrize(
    "current, part, requested, error",
    [
        # Leaving a pre-release line unreleased.
        ("1.2.0a1", "patch", "", "is a pre-release"),
        ("1.2.0a1", "minor", "", "is a pre-release"),
        ("1.2.0a1", "major", "", "is a pre-release"),
        ("1.2.0a1", "preminor", "", "is a pre-release"),
        # Pre-release parts from a final release (pre_n would give X.Y.Zfinal2).
        ("1.1.0", "pre_n", "", "is not a pre-release"),
        ("1.1.0", "pre_l", "", "is not a pre-release"),
        ("1.1.0", "release", "", "is not a pre-release"),
        ("1.1.0", "micro", "", "Unknown part"),
        # Malformed or non-canonical requested versions.
        ("1.1.0", "patch", "1.2.0-alpha.1", "not X.Y.Z"),
        ("1.1.0", "patch", "1.2.0.a1", "not X.Y.Z"),
        ("1.1.0", "patch", "1.2.0a", "not X.Y.Z"),
        ("1.1.0", "patch", "1.2.0a0", "not X.Y.Z"),
        ("1.1.0", "patch", "1.012.0a1", "not X.Y.Z"),
        # Not newer under PEP 440 ordering.
        ("1.1.0", "patch", "1.1.0rc1", "not newer"),
        ("1.1.0", "patch", "1.1.0", "not newer"),
        ("1.1.0", "patch", "1.0.0", "not newer"),
        ("1.1.0", "patch", "1.1.0a1", "not newer"),
        ("1.2.0a2", "patch", "1.2.0a1", "not newer"),
    ],
)
def test_choose_next_version_refuses(current, part, requested, error):
    with pytest.raises(ReleaseError, match=error):
        release_tools.choose_next_version(Version.parse(current), part, requested, [])


def test_choose_next_version_refuses_an_existing_tag():
    with pytest.raises(ReleaseError, match="Tag v1.1.0 already exists"):
        release_tools.choose_next_version(
            Version.parse("1.0.0"), "patch", "1.1.0", ["v1.0.0", "v1.1.0"]
        )


def test_bump_summary():
    assert (
        release_tools.bump_summary("v1.2.0", dry_run=True)
        == "Dry run: would tag and push v1.2.0. Nothing was pushed."
    )
    assert (
        release_tools.bump_summary("v1.2.0", dry_run=False)
        == "Pushed v1.2.0. The Release workflow runs on that tag."
    )
    assert "is a pre-release" in release_tools.bump_summary("v1.2.0rc1", dry_run=False)


# --- Release ------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "tag, short, prerelease",
    [
        ("v1.2.3", "1.2", "false"),
        ("v10.0.0", "10.0", "false"),
        ("v1.2.0a1", "1.2", "true"),
        ("v1.2.0b2", "1.2", "true"),
        ("v1.2.0rc10", "1.2", "true"),
    ],
)
def test_describe_tag(tag, short, prerelease):
    assert release_tools.describe_tag("tag", tag) == {
        "VERSION": tag[1:],
        "VERSION_TAG": tag,
        "SHORT_VERSION": short,
        "IS_PRERELEASE": prerelease,
    }


@pytest.mark.parametrize(
    "ref_type, tag",
    [
        ("branch", "main"),
        ("branch", "v1.2.3"),
        ("tag", "latest"),
        ("tag", "1.2.3"),
        ("tag", "v1.2"),
        ("tag", "v1.2.0-alpha.1"),
        ("tag", "v1.2.0a"),
        ("tag", "v1.2.0.a1"),
        ("tag", "v01.2.3"),
    ],
)
def test_describe_tag_refuses(ref_type, tag):
    with pytest.raises(ReleaseError, match="Run this workflow from a release tag"):
        release_tools.describe_tag(ref_type, tag)


@pytest.mark.parametrize(
    "tags, tag, highest, line_highest",
    [
        ("v1.0.0 v1.1.0 v1.2.0a1", "v1.1.0", True, True),
        ("v1.0.0 v1.1.0 v1.2.0a1", "v1.2.0a1", False, False),
        ("v1.0.0 v1.1.0 v1.2.0a1 v1.2.0rc1", "v1.1.0", True, True),
        ("v1.0.0 v1.1.0 v1.2.0a1 v1.2.0rc1", "v1.2.0rc1", False, False),
        ("v1.0.0 v1.1.0 v1.2.0a1 v1.2.0rc1 v1.2.0", "v1.2.0", True, True),
        ("v1.0.0 v1.1.0 v1.2.0a1 v1.2.0rc1 v1.2.0", "v1.1.0", False, True),
        ("v1.0.0 v1.1.0 v1.2.0a1 v1.2.0rc1 v1.2.0", "v1.2.0a1", False, False),
        ("v1.0.0 v1.1.0 v1.2.0 v1.2.1rc1", "v1.2.0", True, True),
        ("v1.0.0 v1.1.0 v1.2.0 v1.2.1rc1", "v1.2.1rc1", False, False),
        # Numeric, not text, order; tags other than release tags are ignored.
        ("v1.9.0 v1.10.0 latest v2.0 v1.10.1-beta", "v1.10.0", True, True),
        ("v1.9.0 v1.10.0", "v1.9.0", False, True),
        # A tag not (yet) among the tags is not highest unless it outranks them all.
        ("v1.0.0", "v1.1.0", False, False),
    ],
)
def test_rank(tags, tag, highest, line_highest):
    result = release_tools.rank(tag, tags.split())
    assert (result.is_highest, result.is_line_highest) == (highest, line_highest)


@pytest.mark.parametrize("tag", ["v1.2", "v1.2.0-alpha.1", "v1.2.0a", "v1.2.0.a1", "latest"])
def test_rank_refuses(tag):
    with pytest.raises(ReleaseError, match="not a release tag"):
        release_tools.rank(tag, ["v1.1.0"])


def test_dist_name(tmp_path):
    pyproject = tmp_path / "pyproject.toml"
    pyproject.write_text('[project]\nname = "My.Pkg--name_x"\n')
    assert release_tools.dist_name(pyproject) == "my_pkg_name_x"


@pytest.mark.parametrize(
    "files, ok",
    [
        (["pkg-1.2.0-py3-none-any.whl", "pkg-1.2.0.tar.gz"], True),
        (["pkg-1.2.0a1-py3-none-any.whl", "pkg-1.2.0a1.tar.gz"], False),  # other version
        (["pkg-1.2.0-py3-none-any.whl"], False),
        (["pkg-1.2.0.tar.gz"], False),
        (["pkg-1.2.0-py3-none-any.whl", "pkg-1.2.0.tar.gz", "extra.txt"], False),
        (
            [
                "pkg-1.2.0-py3-none-any.whl",
                "pkg-1.2.0-cp312-abi3-linux_x86_64.whl",
                "pkg-1.2.0.tar.gz",
            ],
            False,
        ),
        ([], False),
    ],
)
def test_check_distribution(tmp_path, files, ok):
    for name in files:
        (tmp_path / name).touch()
    if ok:
        release_tools.check_distribution(tmp_path, "pkg", "1.2.0")
    else:
        with pytest.raises(ReleaseError, match="Expected exactly pkg-1.2.0-"):
            release_tools.check_distribution(tmp_path, "pkg", "1.2.0")


def make_release(*assets, draft=False):
    return {
        "tag_name": "v1.2.0",
        "draft": draft,
        "assets": [
            {"id": i, "name": name, "state": state} for i, (name, state) in enumerate(assets)
        ],
    }


WHEEL = ("pkg-1.2.0-py3-none-any.whl", "uploaded")
SDIST = ("pkg-1.2.0.tar.gz", "uploaded")


def test_check_release_none():
    assert release_tools.check_release(None, "pkg", "1.2.0") == release_tools.ReleaseCheck(
        False, [], None
    )


def test_check_release_complete():
    result = release_tools.check_release(make_release(WHEEL, SDIST), "pkg", "1.2.0")
    assert result == release_tools.ReleaseCheck(True, [], None)


def test_check_release_missing_sdist():
    result = release_tools.check_release(make_release(WHEEL), "pkg", "1.2.0")
    assert not result.complete
    assert "exists without its sdist and wheel" in str(result.note)


def test_check_release_deletes_failed_uploads():
    result = release_tools.check_release(
        make_release(WHEEL, ("pkg-1.2.0.tar.gz", "starter")), "pkg", "1.2.0"
    )
    assert not result.complete
    assert result.stale_assets == [(1, "pkg-1.2.0.tar.gz", "starter")]


def test_check_release_draft_is_never_complete():
    result = release_tools.check_release(make_release(WHEEL, SDIST, draft=True), "pkg", "1.2.0")
    assert not result.complete
    assert "unpublished draft" in str(result.note)


@pytest.mark.parametrize(
    "tag, error",
    [
        ("v1.2.0rc1", "is a pre-release"),
        ("v1.2.0-alpha.1", "not a release tag"),
        ("v1.2", "not a release tag"),
    ],
)
def test_check_latest_target_refuses(tag, error):
    with pytest.raises(ReleaseError, match=error):
        release_tools.check_latest_target(tag)


# --- Command line, against a temporary git repository -------------------------------------


def git(repo: Path, *args: str) -> str:
    return subprocess.run(
        ["git", "-c", "user.name=test", "-c", "user.email=test@example.com", *args],
        cwd=repo,
        check=True,
        capture_output=True,
        text=True,
    ).stdout


@pytest.fixture
def repo(tmp_path, monkeypatch):
    """A repository at 1.1.0 with tags v1.0.0, v1.1.0 and v1.2.0a1, standing in for ROOT."""
    root = tmp_path / "repo"
    root.mkdir()
    git(root, "init", "-q")
    (root / "pyproject.toml").write_text(
        '[project]\nname = "my-pkg"\n\n[tool.bumpversion]\ncurrent_version = "1.1.0"\n'
    )
    for tag in ["v1.0.0", "v1.1.0", "v1.2.0a1"]:
        git(root, "commit", "-q", "--allow-empty", "-m", tag)
        git(root, "tag", tag)
    monkeypatch.setattr(release_tools, "ROOT", root)
    output = tmp_path / "output"
    output.touch()
    monkeypatch.setenv("GITHUB_OUTPUT", str(output))
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(tmp_path / "summary"))
    return root


def outputs(repo: Path) -> dict[str, str]:
    lines = (repo.parent / "output").read_text().splitlines()
    return dict(line.split("=", 1) for line in lines)


def test_cli_next_version(repo, capsys):
    assert release_tools.main(["next-version", "--part", "minor"]) == 0
    assert outputs(repo) == {"NEW_VERSION": "1.2.0"}
    assert "1.1.0 -> 1.2.0" in capsys.readouterr().out


def test_cli_next_version_refuses_an_existing_tag(repo, capsys):
    assert release_tools.main(["next-version", "--part", "patch", "--version", "1.2.0a1"]) == 1
    assert "::error::Tag v1.2.0a1 already exists." in capsys.readouterr().out
    assert outputs(repo) == {}


def test_cli_bump_summary(repo):
    assert release_tools.main(["bump-summary", "v1.2.0a1", "--dry-run"]) == 0
    assert "is a pre-release" in (repo.parent / "summary").read_text()


def test_cli_describe_tag(repo):
    assert release_tools.main(["describe-tag", "v1.2.0rc1", "--ref-type", "tag"]) == 0
    assert outputs(repo)["IS_PRERELEASE"] == "true"


def test_cli_rank_reads_refs_from_stdin(repo, monkeypatch):
    import io

    monkeypatch.setattr(
        "sys.stdin", io.StringIO("refs/tags/v1.0.0\nrefs/tags/v1.1.0\nrefs/tags/v1.2.0a1\n")
    )
    assert release_tools.main(["rank", "v1.1.0"]) == 0
    assert outputs(repo) == {"is-highest": "true", "is-line-highest": "true"}


def test_cli_check_dist(repo, tmp_path):
    dist = tmp_path / "dist"
    dist.mkdir()
    (dist / "my_pkg-1.1.0-py3-none-any.whl").touch()
    (dist / "my_pkg-1.1.0.tar.gz").touch()
    assert release_tools.main(["check-dist", "--version", "1.1.0", "--directory", str(dist)]) == 0
    assert release_tools.main(["check-dist", "--version", "1.2.0", "--directory", str(dist)]) == 1


def test_cli_check_latest_moves_to_highest(repo, capsys):
    assert release_tools.main(["check-latest", "v1.1.0", "--only-if-highest", "true"]) == 0
    assert outputs(repo) == {"COMMIT_SHA": git(repo, "rev-parse", "v1.1.0").strip()}
    assert "latest does not exist yet" in capsys.readouterr().out


def test_cli_check_latest_skips_lower_when_only_if_highest(repo, capsys):
    git(repo, "tag", "latest", "v1.1.0")
    assert release_tools.main(["check-latest", "v1.0.0", "--only-if-highest", "true"]) == 0
    assert outputs(repo)["SKIP"] == "true"
    out = capsys.readouterr().out
    assert "::notice::v1.0.0 is not the highest release (v1.1.0)" in out
    assert "latest currently points at v1.1.0" in out


def test_cli_check_latest_moves_lower_by_hand_with_a_warning(repo, capsys):
    assert release_tools.main(["check-latest", "v1.0.0", "--only-if-highest", ""]) == 0
    assert "SKIP" not in outputs(repo)
    assert (
        "::warning::v1.0.0 is not the highest release (v1.1.0); moving latest anyway."
        in capsys.readouterr().out
    )


@pytest.mark.parametrize(
    "tag, error", [("v1.2.0a1", "is a pre-release"), ("v9.9.9", "Tag v9.9.9 does not exist")]
)
def test_cli_check_latest_refuses(repo, capsys, tag, error):
    assert release_tools.main(["check-latest", tag]) == 1
    assert error in capsys.readouterr().out


def test_cli_check_release_finds_a_draft_and_deletes_failed_uploads(repo, monkeypatch, capsys):
    monkeypatch.setenv("GITHUB_REPOSITORY", "owner/repo")
    draft = make_release(("my_pkg-1.1.0-py3-none-any.whl", "starter"), draft=True)
    draft["tag_name"] = "v1.1.0"
    calls = []

    def fake_gh_api(*args):
        calls.append(args)
        if args == ("repos/owner/repo/releases/tags/v1.1.0",):
            raise subprocess.CalledProcessError(1, "gh", stderr="gh: Not Found (HTTP 404)")
        if args[0] == "--paginate":
            return (
                json.dumps({"tag_name": "v1.1.0", "draft": False, "assets": []})
                + "\n"
                + json.dumps(draft)
                + "\n"
            )
        return ""

    monkeypatch.setattr(release_tools, "gh_api", fake_gh_api)
    assert release_tools.main(["check-release", "v1.1.0"]) == 0
    assert outputs(repo) == {"complete": "false"}
    assert ("-X", "DELETE", "repos/owner/repo/releases/assets/0") in calls
    assert "unpublished draft" in capsys.readouterr().out


def test_cli_check_release_fails_on_other_errors(repo, monkeypatch, capsys):
    monkeypatch.setenv("GITHUB_REPOSITORY", "owner/repo")

    def fake_gh_api(*args):
        raise subprocess.CalledProcessError(1, "gh", stderr="gh: Server Error (HTTP 502)")

    monkeypatch.setattr(release_tools, "gh_api", fake_gh_api)
    assert release_tools.main(["check-release", "v1.1.0"]) == 1
    assert (
        "::error::Could not look up release v1.1.0: gh: Server Error (HTTP 502)"
        in capsys.readouterr().out
    )
