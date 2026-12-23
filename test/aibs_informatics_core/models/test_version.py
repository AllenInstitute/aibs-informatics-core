from pytest import mark, param, raises

from aibs_informatics_core.exceptions import ValidationError
from aibs_informatics_core.models.version import Version, VersionStr
from test.base import does_not_raise


@mark.parametrize(
    "input, expected, raises_error",
    [
        param("1.0.0", Version(1, 0, 0), does_not_raise()),
        param("1.0.*", Version(1, 0, None), does_not_raise()),
        param("1.0", Version(1, 0, None), does_not_raise()),
        param("1.*", Version(1, None, None), does_not_raise()),
        param("1", Version(1, None, None), does_not_raise()),
        param("v1", Version(1, None, None), does_not_raise()),
        param("v1.1", Version(1, 1, None), does_not_raise()),
        param("1.2.0a1", Version(1, 2, 0, ("a", 1)), does_not_raise()),
        param("1.2.0b2", Version(1, 2, 0, ("b", 2)), does_not_raise()),
        param("1.2.0rc10", Version(1, 2, 0, ("rc", 10)), does_not_raise()),
        param("v2.0a1", Version(2, 0, None, ("a", 1)), does_not_raise()),
        param("1.0.*a1", None, raises(ValidationError), id="invalid pre-release on wildcard"),
        param("1.2.0c1", None, raises(ValidationError), id="invalid pre-release phase"),
        param("1.2.0rc", None, raises(ValidationError), id="invalid pre-release without number"),
        param("r1.1", None, raises(ValidationError), id="invalid prefix"),
        param("1.1.1.2.3", None, raises(ValidationError), id="invalid Too many versions"),
        param("one.two.three", None, raises(ValidationError), id="invalid non digit versions"),
    ],
)
def test_version(input: str, expected: Version | None, raises_error):
    with raises_error:
        version_str = VersionStr(input)

    if expected is not None:
        assert version_str.major_version == expected.major_version
        assert version_str.minor_version == expected.minor_version
        assert version_str.revision == expected.revision
        assert version_str.version.pre_release == expected.pre_release


@mark.parametrize(
    "this, comparison_operator, other",
    [
        param(VersionStr("1.2.3"), "==", "1.2.3"),
        param(VersionStr("1.2.3").version, "==", VersionStr("1.2.3").version),
        param(VersionStr("1.2.3"), ">", Version(1, 2, 2)),
        param(VersionStr("1.2.3"), ">=", Version(1, 2, 2)),
        param(VersionStr("1.2.3"), ">=", Version(1, 2, 3)),
        param(VersionStr("1.2.3"), "==", Version(1, 2, 3)),
        param(VersionStr("1.2.3"), "<=", Version(1, 2, 3)),
        param(VersionStr("1.2.3"), "<=", Version(1, 2, 4)),
        param(VersionStr("1.2.3"), "<", Version(1, 2, 4)),
        param(VersionStr("1.2.3"), ">", VersionStr("1.2.2")),
        param(VersionStr("1.2.3"), ">=", VersionStr("1.2.2")),
        param(VersionStr("1.2.3"), ">=", VersionStr("1.2.3")),
        param(VersionStr("1.2.3"), "==", VersionStr("1.2.3")),
        param(VersionStr("1.2.3"), "<=", VersionStr("1.2.3")),
        param(VersionStr("1.2.3"), "<=", VersionStr("1.2.4")),
        param(VersionStr("1.2.3"), "<", VersionStr("1.2.4")),
        param(VersionStr("1.0.*"), "<", VersionStr("1.0.1")),
        param(VersionStr("2.*"), ">", VersionStr("1.*")),
        param(VersionStr("2"), ">", VersionStr("1.*")),
        param(VersionStr("1.2.0a1"), "==", "1.2.0a1"),
        param(VersionStr("1.2.0a1"), "<", VersionStr("1.2.0a2")),
        param(VersionStr("1.2.0a2"), "<", VersionStr("1.2.0b1")),
        param(VersionStr("1.2.0b1"), "<", VersionStr("1.2.0rc1")),
        param(VersionStr("1.2.0rc1"), "<", VersionStr("1.2.0")),
        param(VersionStr("1.2.0rc1"), ">", VersionStr("1.1.9")),
        param(VersionStr("1.2.0rc1"), ">=", Version(1, 1, 0)),
    ],
)
def test__Version__comparison(this, other, comparison_operator):
    if comparison_operator == "==":
        assert this == other
    elif comparison_operator == "<":
        assert this < other
    elif comparison_operator == ">":
        assert this > other
    elif comparison_operator == "<=":
        assert this <= other
    elif comparison_operator == ">=":
        assert this >= other
    else:
        assert False


@mark.parametrize(
    "lower, higher",
    [
        param("1.2.0rc1", "1.2.0", id="pre-release before final"),
        param("1.2.0rc2", "1.2.0rc10", id="pre-release number compared numerically"),
        param("1.9.0", "1.10.0", id="minor compared numerically"),
    ],
)
def test__VersionStr__ordering_operators_agree(lower: str, higher: str):
    # str compares these by characters, which disagrees with version order in each case.
    low, high = VersionStr(lower), VersionStr(higher)
    assert low < high
    assert low <= high
    assert not low > high
    assert not low >= high
    assert high > low
    assert high >= low
    assert not high < low
    assert not high <= low


def test__unsupported_comparisons():
    assert not Version(1, 2, 3) == 1.2
    assert Version(1, 2, 3) is not None
    assert not VersionStr("1.2.3") == 1.2
    assert not VersionStr("1.2.3") == "1.2.a13bc"
    assert not VersionStr("1.2.0rc1") == VersionStr("1.2.0")
