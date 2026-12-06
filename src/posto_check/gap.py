import polars as pl

MIN_GROUP = 5


def add_gaps(prices: pl.DataFrame) -> pl.DataFrame:
    """Add week, median, n_group and gap = (price - median) / median per (product, uf, municipio, week)."""
    key = ["product", "uf", "municipio", "week"]
    return (
        prices.with_columns(week=pl.col("date").dt.truncate("1w"))  # Monday, same as util.week_start
        .sort("date")
        .unique(["cnpj", "product", "week"], keep="last", maintain_order=True)
        .with_columns(
            median=pl.col("price").median().over(key),
            n_group=pl.len().over(key),
        )
        .with_columns(
            gap=pl.when(pl.col("n_group") >= MIN_GROUP)
            .then((pl.col("price") - pl.col("median")) / pl.col("median"))
            .otherwise(None)
        )
    )


def latest(prices: pl.DataFrame) -> pl.DataFrame:
    return prices.sort("date").unique(["cnpj", "product"], keep="last", maintain_order=True)
