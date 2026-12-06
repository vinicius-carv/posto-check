from datetime import date

import polars as pl
import pytest

from posto_check.gap import add_gaps, latest
from posto_check.util import week_start


def frame(rows):
    """rows: (cnpj, product, uf, municipio, date, price)"""
    return pl.DataFrame(
        rows,
        schema=["cnpj", "product", "uf", "municipio", "date", "price"],
        orient="row",
    ).with_columns(pl.col("date").cast(pl.Date))


D = date(2025, 11, 5)  # Wednesday; week starts 2025-11-03


def group(prices, product="gasolina", uf="SP", mun="X", d=D):
    return [(f"{uf}{mun}{i}", product, uf, mun, d, p) for i, p in enumerate(prices)]


def test_gap_value():
    out = add_gaps(frame(group([5.0, 6.0, 6.0, 6.0, 7.0])))
    low = out.filter(pl.col("price") == 5.0).row(0, named=True)
    assert low["gap"] == pytest.approx(-1 / 6)
    assert low["median"] == 6.0 and low["n_group"] == 5
    assert low["week"] == week_start(D)


def test_small_group_no_gap():
    out = add_gaps(frame(group([5.0, 6.0, 6.0, 7.0])))
    assert out.height == 4
    assert out["gap"].null_count() == 4


def test_groups_split_by_week_and_product():
    rows = group([5.0] * 5) + group([8.0] * 5, d=date(2025, 11, 12))
    rows += [(f"p{i}", "etanol", "SP", "X", D, 4.0) for i in range(5)]
    out = add_gaps(frame(rows))
    meds = out.group_by(["product", "week"]).agg(pl.col("median").first())
    assert sorted(meds["median"].to_list()) == [4.0, 5.0, 8.0]


def test_same_name_other_uf_separate():
    rows = group([5.0] * 5, uf="PI", mun="BOM JESUS") + group([9.0] * 5, uf="RS", mun="BOM JESUS")
    out = add_gaps(frame(rows))
    assert set(out["median"].to_list()) == {5.0, 9.0}
    assert set(out["n_group"].to_list()) == {5}


def test_one_price_per_station_week_latest_date():
    rows = group([5.0, 6.0, 6.0, 6.0, 7.0])
    rows.append(("SPX0", "gasolina", "SP", "X", date(2025, 11, 6), 5.5))
    out = add_gaps(frame(rows))
    assert out.height == 5
    assert out.filter(pl.col("cnpj") == "SPX0")["price"][0] == 5.5


def test_latest_picks_most_recent():
    rows = [
        ("a", "gasolina", "SP", "X", date(2025, 11, 3), 5.0),
        ("a", "gasolina", "SP", "X", date(2025, 11, 12), 6.0),
        ("a", "etanol", "SP", "X", date(2025, 11, 3), 4.0),
    ]
    out = latest(add_gaps(frame(rows)))
    assert out.height == 2
    assert out.filter(pl.col("product") == "gasolina")["price"][0] == 6.0
