"""Release decisions for the workflows in .github/workflows.

Each subcommand makes one decision that a release workflow needs: which version to bump to,
what a release tag means, whether a tag is the highest release, and whether a release or a
build is complete. The workflows only fetch inputs and act on the results, so the logic lives
here, where tests (test_release_tools.py) can cover it.

Results are written as step outputs (KEY=value lines appended to $GITHUB_OUTPUT, or printed
when that is unset). A refusal is printed as an ::error:: workflow command and exits 1.

Standard library only, so the runner's python3 (3.11 or newer) runs it without an install step.

Versions are PEP 440 in canonical form, limited to what this project releases: final releases
X.Y.Z and pre-releases X.Y.Z{a|b|rc}N with N >= 1. Release tags are v<version>.
"""

from __future__ import annotations

import argparse
import functools
import json
import os
import re
import subprocess
import sys
import tomllib
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, replace
from fnmatch import fnmatch
from pathlib import Path

# The repository root: this file is .github/scripts/release_tools.py.
ROOT = Path(__file__).resolve().parents[2]

# Pre-release phases in PEP 440 order. A final release sorts after all of them.
PHASES = ("a", "b", "rc")

# No leading zeros and N >= 1, so every accepted version is already in canonical form and the
# built files carry exactly this version.
VERSION_RE = re.compile(r"(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)(?:(a|b|rc)([1-9]\d*))?")

# Bump Version parts. From a final release: major, minor and patch give the next final
# release, and premajor, preminor and prepatch give the first alpha of it (1.1.0 -> 1.2.0a1).
# From a pre-release: pre_n bumps N (a1 -> a2), pre_l moves to the next phase
# (a2 -> b1 -> rc1 -> final), and release goes straight to the final release.
FINAL_PARTS = ("major", "minor", "patch")
START_PRE_PARTS = ("premajor", "preminor", "prepatch")
PRE_PARTS = ("pre_n", "pre_l", "release")
PARTS = FINAL_PARTS + START_PRE_PARTS + PRE_PARTS

PRERELEASE_NOTE = (
    "{tag} is a pre-release: it is published to PyPI but never marked latest, "
    "and its docs are not deployed."
)


class ReleaseError(Exception):
    """A refusal. main() prints it as an ::error:: workflow command and exits 1."""


@functools.total_ordering
@dataclass(frozen=True)
class Version:
    major: int
    minor: int
    patch: int
    # "a", "b" or "rc" and its number N for a pre-release; None and None for a final release.
    phase: str | None = None
    number: int | None = None

    @classmethod
    def parse(cls, text: str) -> Version:
        match = VERSION_RE.fullmatch(text)
        if match is None:
            raise ReleaseError(
                f"'{text}' is not X.Y.Z or X.Y.Z{{a|b|rc}}N with N >= 1 "
                "(canonical PEP 440, e.g. 1.2.0a1; not 1.2.0-alpha.1 or 1.02.0)."
            )
        major, minor, patch, phase, number = match.groups()
        return cls(int(major), int(minor), int(patch), phase, int(number) if number else None)

    @classmethod
    def from_tag(cls, tag: str) -> Version:
        if not tag.startswith("v"):
            raise ReleaseError(
                f"'{tag}' is not a release tag (expected vX.Y.Z or vX.Y.Z{{a|b|rc}}N)."
            )
        try:
            return cls.parse(tag[1:])
        except ReleaseError:
            raise ReleaseError(
                f"'{tag}' is not a release tag (expected vX.Y.Z or vX.Y.Z{{a|b|rc}}N)."
            ) from None

    def __str__(self) -> str:
        pre = f"{self.phase}{self.number}" if self.phase else ""
        return f"{self.major}.{self.minor}.{self.patch}{pre}"

    @property
    def tag(self) -> str:
        return f"v{self}"

    @property
    def is_prerelease(self) -> bool:
        return self.phase is not None

    @property
    def final(self) -> Version:
        """The final release this version is, or precedes."""
        return Version(self.major, self.minor, self.patch)

    def _sort_key(self) -> tuple[int, int, int, int, int]:
        # PEP 440 order: 1.2.0a1 < 1.2.0a2 < 1.2.0b1 < 1.2.0rc1 < 1.2.0.
        phase_rank = PHASES.index(self.phase) if self.phase else len(PHASES)
        return (self.major, self.minor, self.patch, phase_rank, self.number or 0)

    def __lt__(self, other: object) -> bool:
        if not isinstance(other, Version):
            return NotImplemented
        return self._sort_key() < other._sort_key()


def parse_tags(tags: Iterable[str]) -> list[Version]:
    """The release versions among tag names (refs/tags/ prefix optional); others are skipped."""
    versions = []
    for tag in tags:
        tag = tag.strip().removeprefix("refs/tags/")
        try:
            versions.append(Version.from_tag(tag))
        except ReleaseError:
            continue
    return versions


# --- Bump Version -------------------------------------------------------------------------


def increment(current: Version, part: str) -> Version:
    """The version after current when bumping part."""
    if part in FINAL_PARTS or part in START_PRE_PARTS:
        if current.is_prerelease:
            raise ReleaseError(
                f"{current} is a pre-release: use pre_n, pre_l or release, or set version."
            )
        final_part = part.removeprefix("pre")
        if final_part == "major":
            new = Version(current.major + 1, 0, 0)
        elif final_part == "minor":
            new = Version(current.major, current.minor + 1, 0)
        else:
            new = Version(current.major, current.minor, current.patch + 1)
        # A pre-release names the release it precedes, so it starts from the next version:
        # 1.1.0a1 would sort before 1.1.0.
        return replace(new, phase="a", number=1) if part in START_PRE_PARTS else new

    if part in PRE_PARTS:
        if current.phase is None or current.number is None:
            raise ReleaseError(
                f"{current} is not a pre-release: start one with premajor, preminor or "
                "prepatch, or set version (e.g. X.Y.Za1)."
            )
        if part == "pre_n":
            return replace(current, number=current.number + 1)
        if part == "release" or current.phase == PHASES[-1]:
            return current.final
        # pre_l: the next phase, numbered from 1 again (a2 -> b1).
        return replace(current, phase=PHASES[PHASES.index(current.phase) + 1], number=1)

    raise ReleaseError(f"Unknown part '{part}' (expected one of {', '.join(PARTS)}).")


def choose_next_version(
    current: Version, part: str, requested: str, existing_tags: Iterable[str]
) -> Version:
    """The version Bump Version bumps to: requested if given, else current bumped by part.

    Refuses a version that is not newer than current under PEP 440 ordering, so a bump never
    goes backwards, and a version whose tag already exists.
    """
    new = Version.parse(requested) if requested else increment(current, part)
    if new <= current:
        raise ReleaseError(f"{new} is not newer than the current version {current}.")
    if new.tag in {tag.strip() for tag in existing_tags}:
        raise ReleaseError(f"Tag {new.tag} already exists.")
    return new


def bump_summary(tag: str, dry_run: bool) -> str:
    if dry_run:
        message = f"Dry run: would tag and push {tag}. Nothing was pushed."
    else:
        message = f"Pushed {tag}. The Release workflow runs on that tag."
    if Version.from_tag(tag).is_prerelease:
        message += " " + PRERELEASE_NOTE.format(tag=tag)
    return message


# --- Release ------------------------------------------------------------------------------


def describe_tag(ref_type: str, tag: str) -> dict[str, str]:
    """Step outputs for the release tag the Release workflow runs from."""
    try:
        if ref_type != "tag":
            raise ReleaseError(f"not a tag: {ref_type}")
        version = Version.from_tag(tag)
    except ReleaseError:
        raise ReleaseError(
            f"Run this workflow from a release tag (vX.Y.Z or vX.Y.Z{{a|b|rc}}N), not '{tag}'."
        ) from None
    return {
        "VERSION": str(version),
        "VERSION_TAG": version.tag,
        "SHORT_VERSION": f"{version.major}.{version.minor}",
        "IS_PRERELEASE": _bool(version.is_prerelease),
    }


@dataclass(frozen=True)
class Rank:
    is_highest: bool
    is_line_highest: bool
    highest: Version | None
    line_highest: Version | None


def rank(tag: str, tags: Iterable[str]) -> Rank:
    """Whether tag is the highest final release among tags, and the highest of its X.Y line.

    Only final releases are ranked: a pre-release tag is never highest, and pre-release tags
    are left out, so they never hold back a final release.
    """
    version = Version.from_tag(tag)
    finals = [v for v in parse_tags(tags) if not v.is_prerelease]
    line = [v for v in finals if (v.major, v.minor) == (version.major, version.minor)]
    highest = max(finals, default=None)
    line_highest = max(line, default=None)
    if version.is_prerelease:
        return Rank(False, False, highest, line_highest)
    return Rank(version == highest, version == line_highest, highest, line_highest)


def dist_name(pyproject: Path) -> str:
    """The project's name as wheel and sdist file names spell it (my-pkg.name -> my_pkg_name)."""
    name = tomllib.loads(pyproject.read_text())["project"]["name"]
    return re.sub(r"[-_.]+", "_", name).lower()


def check_distribution(directory: Path, dist: str, version: str) -> None:
    """Refuses unless directory holds exactly one wheel and one sdist of dist at version."""
    names = sorted(path.name for path in directory.iterdir()) if directory.is_dir() else []
    wheels = [name for name in names if fnmatch(name, f"{dist}-{version}-*.whl")]
    sdist = f"{dist}-{version}.tar.gz"
    if len(wheels) != 1 or sdist not in names or len(names) != 2:
        raise ReleaseError(
            f"Expected exactly {dist}-{version}-*.whl and {sdist} in {directory}/, "
            f"found: {' '.join(names) or 'nothing'}"
        )


@dataclass(frozen=True)
class ReleaseCheck:
    complete: bool
    # (id, name, state) of assets left by a failed upload, to delete before attaching again.
    stale_assets: list[tuple[int, str, str]]
    note: str | None


def check_release(release: dict | None, dist: str, version: str) -> ReleaseCheck:
    """Whether a GitHub release (as the REST API returns it) has its sdist and wheel.

    Only assets in the "uploaded" state count. A failed upload can leave an asset in the
    "starter" state under its real name, and the upload step skips names that exist, so such
    an asset is returned for deletion. A draft is never complete: action-gh-release creates the
    release as a draft and publishes it only after the uploads.
    """
    if release is None:
        return ReleaseCheck(False, [], None)
    tag = release["tag_name"]
    stale = []
    names = set()
    for asset in release["assets"]:
        if asset["state"] == "uploaded":
            names.add(asset["name"])
        else:
            stale.append((asset["id"], asset["name"], asset["state"]))
    has_wheel = any(fnmatch(name, f"{dist}-{version}-*.whl") for name in names)
    has_sdist = f"{dist}-{version}.tar.gz" in names
    if release["draft"]:
        note = (
            f"Release {tag} is an unpublished draft; "
            "attaching any missing files and publishing it."
        )
        return ReleaseCheck(False, stale, note)
    if has_wheel and has_sdist:
        return ReleaseCheck(True, stale, None)
    return ReleaseCheck(
        False, stale, f"Release {tag} exists without its sdist and wheel; attaching them."
    )


# --- Tag Latest ---------------------------------------------------------------------------


def check_latest_target(tag: str) -> Version:
    """Refuses anything but a final release tag: `latest` never points at a pre-release."""
    try:
        version = Version.from_tag(tag)
    except ReleaseError:
        raise ReleaseError(f"'{tag}' is not a release tag (expected vX.Y.Z).") from None
    if version.is_prerelease:
        raise ReleaseError(
            f"'{tag}' is a pre-release; latest only ever points at a final release (vX.Y.Z)."
        )
    return version


# --- Command line -------------------------------------------------------------------------


def _bool(value: bool) -> str:
    return "true" if value else "false"


def set_outputs(outputs: dict[str, str]) -> None:
    lines = "".join(f"{key}={value}\n" for key, value in outputs.items())
    path = os.environ.get("GITHUB_OUTPUT")
    if path:
        with open(path, "a") as file:
            file.write(lines)
    else:
        print(lines, end="")


def write_summary(message: str) -> None:
    print(message)
    path = os.environ.get("GITHUB_STEP_SUMMARY")
    if path:
        with open(path, "a") as file:
            file.write(message + "\n")


def run(*args: str) -> str:
    return subprocess.run(args, cwd=ROOT, check=True, capture_output=True, text=True).stdout


def git_tags() -> list[str]:
    return run("git", "tag", "--list", "v*").splitlines()


def gh_api(*args: str) -> str:
    return run("gh", "api", *args)


def find_release(repository: str, tag: str) -> dict | None:
    """The release for tag, including a draft, or None. Errors other than 404 are raised."""
    try:
        return json.loads(gh_api(f"repos/{repository}/releases/tags/{tag}"))
    except subprocess.CalledProcessError as error:
        if "HTTP 404" not in error.stderr:
            raise ReleaseError(
                f"Could not look up release {tag}: {error.stderr.strip()}"
            ) from None
    # The tag endpoint does not serve drafts.
    for line in gh_api("--paginate", f"repos/{repository}/releases", "--jq", ".[]").splitlines():
        release = json.loads(line)
        if release["draft"] and release["tag_name"] == tag:
            return release
    return None


def cmd_next_version(args: argparse.Namespace) -> None:
    config = tomllib.loads((ROOT / "pyproject.toml").read_text())
    current = Version.parse(config["tool"]["bumpversion"]["current_version"])
    if args.version:
        print(f"::notice::Using version {args.version}; part '{args.part}' is ignored.")
    new = choose_next_version(current, args.part, args.version, git_tags())
    print(f"{current} -> {new}")
    set_outputs({"NEW_VERSION": str(new)})


def cmd_bump_summary(args: argparse.Namespace) -> None:
    write_summary(bump_summary(args.tag, args.dry_run))


def cmd_describe_tag(args: argparse.Namespace) -> None:
    set_outputs(describe_tag(args.ref_type, args.tag))


def cmd_rank(args: argparse.Namespace) -> None:
    version = Version.from_tag(args.tag)
    result = rank(args.tag, sys.stdin.read().splitlines())
    if version.is_prerelease:
        print(f"{args.tag}: a pre-release, never the highest release or the highest of its line")
    else:
        print(
            f"{args.tag}: highest release {_tag_or_none(result.highest)} "
            f"(is highest: {_bool(result.is_highest)}); "
            f"highest of v{version.major}.{version.minor}.x "
            f"{_tag_or_none(result.line_highest)} "
            f"(is highest of its line: {_bool(result.is_line_highest)})"
        )
    set_outputs(
        {
            "is-highest": _bool(result.is_highest),
            "is-line-highest": _bool(result.is_line_highest),
        }
    )


def _tag_or_none(version: Version | None) -> str:
    return version.tag if version else "none"


def cmd_check_dist(args: argparse.Namespace) -> None:
    check_distribution(Path(args.directory), dist_name(ROOT / "pyproject.toml"), args.version)
    print(f"{args.directory}/ holds exactly the sdist and wheel of {args.version}.")


def cmd_check_release(args: argparse.Namespace) -> None:
    version = Version.from_tag(args.tag)
    repository = os.environ["GITHUB_REPOSITORY"]
    release = find_release(repository, args.tag)
    result = check_release(release, dist_name(ROOT / "pyproject.toml"), str(version))
    for asset_id, name, state in result.stale_assets:
        print(f"::notice::Deleting asset {name}, left in state '{state}' by a failed upload.")
        gh_api("-X", "DELETE", f"repos/{repository}/releases/assets/{asset_id}")
    if result.note:
        print(f"::notice::{result.note}")
    set_outputs({"complete": _bool(result.complete)})


def cmd_check_latest(args: argparse.Namespace) -> None:
    version = check_latest_target(args.tag)
    try:
        commit = run("git", "rev-parse", "-q", "--verify", f"refs/tags/{version.tag}^{{commit}}")
    except subprocess.CalledProcessError:
        raise ReleaseError(f"Tag {version.tag} does not exist.") from None
    outputs = {"COMMIT_SHA": commit.strip()}
    result = rank(version.tag, git_tags())
    if not result.is_highest:
        highest = _tag_or_none(result.highest)
        if args.only_if_highest:
            print(
                f"::notice::{version.tag} is not the highest release ({highest}); "
                "leaving latest where it is."
            )
            outputs["SKIP"] = "true"
        else:
            print(
                f"::warning::{version.tag} is not the highest release ({highest}); "
                "moving latest anyway."
            )
    try:
        previous = run("git", "describe", "--tags", "--match", "v[0-9]*", "refs/tags/latest")
        print(f"latest currently points at {previous.strip()}")
    except subprocess.CalledProcessError:
        print("latest does not exist yet")
    set_outputs(outputs)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    commands = parser.add_subparsers(required=True)

    command = commands.add_parser("next-version", help="Bump Version: the version to bump to")
    command.add_argument("--part", required=True, choices=PARTS)
    command.add_argument("--version", default="", help="exact new version; overrides --part")
    command.set_defaults(func=cmd_next_version)

    command = commands.add_parser("bump-summary", help="Bump Version: the run's summary")
    command.add_argument("tag")
    command.add_argument("--dry-run", action="store_true")
    command.set_defaults(func=cmd_bump_summary)

    command = commands.add_parser("describe-tag", help="Release: outputs for the release tag")
    command.add_argument("tag")
    command.add_argument("--ref-type", required=True, help="github.ref_type")
    command.set_defaults(func=cmd_describe_tag)

    command = commands.add_parser("rank", help="rank tag among the tag names on stdin")
    command.add_argument("tag")
    command.set_defaults(func=cmd_rank)

    command = commands.add_parser("check-dist", help="Release: check the built sdist and wheel")
    command.add_argument("--version", required=True)
    command.add_argument("--directory", default="dist")
    command.set_defaults(func=cmd_check_dist)

    command = commands.add_parser("check-release", help="Release: does the GitHub release exist")
    command.add_argument("tag")
    command.set_defaults(func=cmd_check_release)

    command = commands.add_parser("check-latest", help="Tag Latest: may latest move to tag")
    command.add_argument("tag")
    command.add_argument(
        "--only-if-highest",
        type=lambda value: value == "true",
        default=False,
        help="'true' to leave latest alone unless tag is the highest release",
    )
    command.set_defaults(func=cmd_check_latest)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        args.func(args)
    except ReleaseError as error:
        print(f"::error::{error}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
