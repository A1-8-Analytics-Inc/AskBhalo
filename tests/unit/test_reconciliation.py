import polars as pl

from data_platform.quality.reconciliation import is_standardizable_row, split_standardized_frame


def test_source_to_standardized_loss_is_counted():
    frame = pl.DataFrame(
        {
            "market_date": ["2025-01-01", None, "2025-01-01"],
            "hour_ending": [1, 2, 25],
            "ontario_demand_mw": [100.0, 110.0, 120.0],
            "market_demand_mw": [110.0, 120.0, 130.0],
        }
    )
    valid, invalid, dupes = split_standardized_frame(frame)
    assert valid.height == 1
    assert invalid.height == 2
    assert dupes == 0
    assert is_standardizable_row(valid.iter_rows(named=True).__next__())


def test_duplicate_grain_extra_rows():
    frame = pl.DataFrame(
        {
            "market_date": ["2025-01-01", "2025-01-01", "2025-01-01"],
            "hour_ending": [1, 1, 2],
            "ontario_demand_mw": [100.0, 101.0, 120.0],
            "market_demand_mw": [110.0, 111.0, 130.0],
        }
    )
    valid, invalid, dupes = split_standardized_frame(frame)
    assert invalid.height == 0
    assert valid.height == 2
    assert dupes == 1
