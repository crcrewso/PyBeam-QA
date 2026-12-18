"""The decision module (core/decision.py): one boundary rule, a stated resolution, and a borderline flag."""
import pytest

from core import criteria
from core.decision import Bound, Criterion, at_resolution, combine

WL = criteria.winston_lutz(1.0)
AS1200_PIXEL_MM = 0.336  # one AS1200 pixel at isocentre (SID 1000 mm)


@pytest.mark.parametrize("value, resolution, expected", [
    (1.005, 0.01, 1.01),    # half away from zero, in decimal: binary floating point would give 1.00
    (1.004, 0.01, 1.0),
    (-1.005, 0.01, -1.01),
    (44.5, 1, 45.0),
    (0.25, 0.5, 0.5),
])
def test_values_are_rounded_to_the_resolution_half_away_from_zero(value, resolution, expected):
    assert at_resolution(value, resolution) == expected


@pytest.mark.parametrize("value, passed", [(1.008, False), (1.004, False), (1.0000001, False), (1.0, True),
                                           (0.999, True), (1.01, False)])
def test_decided_as_measured_with_the_tolerance_passing(value, passed):
    """A value over the tolerance fails however little it is over; the tolerance itself passes."""
    assert WL.decide(value).passed is passed


def test_a_value_over_the_tolerance_never_passes_by_rounding():
    """40.4 HU against 40 HU fails, as it does in pylinac; rounding it to 40 first would pass it."""
    assert criteria.catphan_hu(40).decide(40.4).passed is False
    assert criteria.catphan_thickness(0.2).decide(0.2049).passed is False
    assert criteria.catphan_low_contrast(2).decide(1.6).passed is False   # "at least": 1.6 is not 2


def test_floating_point_noise_is_not_a_failure():
    """abs(50.2 - 50.0) is 0.20000000000000284 in binary floating point; that is the tolerance, not over it."""
    assert abs(50.2 - 50.0) > 0.2
    assert criteria.catphan_geometry(0.2).decide(abs(50.2 - 50.0)).passed is True
    assert criteria.catphan_geometry(0.2).decide(0.2 + 1e-6).passed is False


@pytest.mark.parametrize("value, shown, passed", [
    (1.004, 1.004, False),    # "1 mm: FAIL" would look like a mistake, so a digit is added
    (1.0004, 1.0004, False),
    (1.008, 1.01, False),     # the display resolution already agrees with the outcome
    (0.996, 1.0, True),
    (1.0, 1.0, True),
])
def test_the_value_shown_never_contradicts_the_outcome(value, shown, passed):
    decision = WL.decide(value)
    assert decision.passed is passed
    assert decision.decided_value == shown


@pytest.mark.parametrize("value, outcome", [
    (0.0, "PASS"), (0.5, "PASS"),              # more than a pixel inside the tolerance
    (0.7, "PASS (borderline)"), (1.0, "PASS (borderline)"),
    (1.01, "FAIL (borderline)"), (1.3, "FAIL (borderline)"),
    (1.5, "FAIL"),                             # more than a pixel outside
])
def test_winston_lutz_borderline_band_is_one_pixel_at_isocentre(value, outcome):
    assert WL.decide(value, step=AS1200_PIXEL_MM).outcome == outcome


def test_counts_have_no_borderline_band():
    low_contrast = criteria.catphan_low_contrast(2)
    assert low_contrast.bound is Bound.AT_LEAST
    assert low_contrast.decide(2).outcome == "PASS"
    assert low_contrast.decide(1).outcome == "FAIL"
    assert low_contrast.decide(3).outcome == "PASS"


def test_the_default_band_is_one_resolution_step():
    hu = criteria.catphan_hu(40)
    assert hu.decide(39).outcome == "PASS (borderline)"
    assert hu.decide(38).outcome == "PASS"
    assert hu.decide(41).outcome == "FAIL (borderline)"
    assert hu.decide(44).outcome == "FAIL"


def test_combining_decisions():
    c = Criterion("x", 1.0, 0.01, "mm", step=0.1)
    clear_pass, edge_pass, edge_fail, clear_fail = c.decide(0.5), c.decide(0.95), c.decide(1.05), c.decide(2.0)
    assert combine([clear_pass, clear_pass]) == (True, False)
    assert combine([clear_pass, edge_pass]) == (True, True)     # any borderline member makes a pass borderline
    assert combine([edge_fail, clear_pass]) == (False, True)    # every failure borderline: a borderline fail
    assert combine([edge_fail, clear_fail]) == (False, False)   # one clear failure: a clear fail


def test_a_decision_describes_its_rule():
    text = WL.decide(1.008, step=AS1200_PIXEL_MM).describe()
    assert text == "1.01 mm: FAIL (borderline) (at most 1 mm, as measured)"
    assert WL.decide(1.004, step=AS1200_PIXEL_MM).describe() == "1.004 mm: FAIL (borderline) (at most 1 mm, as measured)"
