from data_platform.canonical.oeb import _pct
from data_platform.governance.zero_semantics import UNKNOWN_ZERO_ORIGIN, classify_published_zero, preserve_numeric


def test_zero_denominator_growth_is_null():
    assert _pct(10, 0) is None
    assert _pct(10, None) is None
    assert abs(_pct(110, 100) - 10.0) < 1e-9


def test_oeb_demand_is_not_ieso_demand_unit():
    assert classify_published_zero(publisher_blank_to_zero=True) == UNKNOWN_ZERO_ORIGIN
    assert preserve_numeric(0, publisher_blank_to_zero=True) == 0
