import re
from dataclasses import dataclass
from functools import total_ordering
from re import Pattern
from typing import ClassVar

from aibs_informatics_core.collections import ValidatedStr

# PEP 440 pre-release phases, in release order. A final release sorts after all of them.
PRE_RELEASE_PHASES: tuple[str, ...] = ("a", "b", "rc")


@total_ordering
@dataclass
class Version:
    """A structured version with major, minor, and revision components."""

    major_version: int
    minor_version: int | None = None
    revision: int | None = None
    pre_release: tuple[str, int] | None = None
    """PEP 440 pre-release phase and number, e.g. ``("rc", 1)`` for ``1.2.0rc1``."""

    def _sort_key(self) -> tuple:
        # 1.2.0a1 < 1.2.0b1 < 1.2.0rc1 < 1.2.0
        if self.pre_release is None:
            pre_release_key = (len(PRE_RELEASE_PHASES), 0)
        else:
            phase, number = self.pre_release
            pre_release_key = (PRE_RELEASE_PHASES.index(phase), number)
        return (
            self.major_version,
            self.minor_version or -1,
            self.revision or -1,
            pre_release_key,
        )

    def __eq__(self, other: object) -> bool:
        """Compare version equality component by component."""
        if isinstance(other, Version):
            return self._sort_key() == other._sort_key()
        elif isinstance(other, VersionStr):
            return self == other.version
        else:
            return False

    def __lt__(self, other: object) -> bool:
        """Compare version ordering component by component."""
        if isinstance(other, Version):
            return self._sort_key() < other._sort_key()
        elif isinstance(other, VersionStr):
            return self < other.version
        else:
            return NotImplemented


class VersionStr(ValidatedStr):
    """Version String

    Version String      Major   Minor   Revision
    --------------   ------------------------------
        1.0.0             1       0        0
        1.0.*             1       0       any
        1.0               1       0       any
        1.*               1      any      any
        1                 1      any      any
        1.2.0rc1          1       2        0       (PEP 440 pre-release, sorts before 1.2.0)


    """

    regex_pattern: ClassVar[Pattern] = re.compile(
        r"(?:v?)(?:(\d+))(?:\.(\d+))?(?:\.(\*|\d+))?(?:(?<!\*)(a|b|rc)(\d+))?"
    )

    @property
    def version(self) -> Version:
        """Parse the version string into a ``Version`` object."""
        major_str, minor_str, revision_str, pre_phase, pre_number = self.get_match_groups()
        return Version(
            major_version=int(major_str),
            minor_version=int(minor_str) if minor_str and minor_str != "*" else None,
            revision=int(revision_str) if revision_str and revision_str != "*" else None,
            pre_release=(pre_phase, int(pre_number)) if pre_phase else None,
        )

    @property
    def major_version(self) -> int:
        """The major version number."""
        return self.version.major_version

    @property
    def minor_version(self) -> int | None:
        """The minor version number, or None if not specified."""
        return self.version.minor_version

    @property
    def revision(self) -> int | None:
        """The revision number, or None if not specified."""
        return self.version.revision

    def __eq__(self, other: object) -> bool:
        """Compare version string equality."""
        if isinstance(other, Version):
            return self.version == other
        elif isinstance(other, VersionStr):
            return self.version == other.version
        elif isinstance(other, str):
            try:
                other = VersionStr(other)
            except ValueError:
                return False
            else:
                return self == other
        else:
            return False

    def __lt__(self, other: object) -> bool:
        """Compare version string ordering."""
        if isinstance(other, Version):
            return self.version < other
        elif isinstance(other, VersionStr):
            return self.version < other.version
        else:
            return NotImplemented

    # str defines >, <= and >= as character comparisons, so these must be overridden too.
    # Otherwise "1.2.0rc1" > "1.2.0" and "1.9.0" > "1.10.0" would compare as plain strings.
    def __le__(self, other: object) -> bool:
        """Compare version string ordering."""
        if isinstance(other, Version):
            return self.version <= other
        elif isinstance(other, VersionStr):
            return self.version <= other.version
        else:
            return NotImplemented

    def __gt__(self, other: object) -> bool:
        """Compare version string ordering."""
        if isinstance(other, Version):
            return self.version > other
        elif isinstance(other, VersionStr):
            return self.version > other.version
        else:
            return NotImplemented

    def __ge__(self, other: object) -> bool:
        """Compare version string ordering."""
        if isinstance(other, Version):
            return self.version >= other
        elif isinstance(other, VersionStr):
            return self.version >= other.version
        else:
            return NotImplemented
