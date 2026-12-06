import io
import re
import zipfile
from pathlib import Path

import polars as pl

from posto_check.util import br_float, canonical_product, cnpj_digits


class SchemaError(ValueError):
    pass


# Header aliases for older ANP files; keys are the canonical header names.
_ALIASES: dict[str, list[str]] = {}


def _decode(raw: bytes) -> str:
    try:
        return raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        return raw.decode("latin-1")


def _read_texts(path: Path) -> list[str]:
    """Text of a CSV, or of every CSV inside a zip (PMQC yearly zips hold one per month)."""
    path = Path(path)
    if path.suffix.lower() != ".zip":
        return [_decode(path.read_bytes())]
    with zipfile.ZipFile(path) as z:
        names = sorted(n for n in z.namelist() if n.lower().endswith(".csv"))
        if not names:
            raise SchemaError(f"{path.name}: no CSV in zip")
        return [_decode(z.read(n)) for n in names]


def _csv(path: Path, required: list[str]) -> pl.DataFrame:
    # every column as string; quoted fields may contain ";"
    dfs = [
        pl.read_csv(io.StringIO(t), separator=";", infer_schema=False)
        for t in _read_texts(path)
    ]
    dfs = [_check(d.rename({c: c.strip() for c in d.columns}), required, path) for d in dfs]
    return pl.concat(dfs, how="vertical_relaxed")


def _check(df: pl.DataFrame, required: list[str], path: Path) -> pl.DataFrame:
    ren = {a: k for k, al in _ALIASES.items() for a in al if a in df.columns and k not in df.columns}
    df = df.rename(ren)
    missing = [c for c in required if c not in df.columns]
    if missing:
        raise SchemaError(f"{Path(path).name}: missing columns {missing}")
    return df


def _cnpj(col: str) -> pl.Expr:
    return pl.col(col).map_elements(cnpj_digits, return_dtype=pl.String)


_PRICE_COLS = {
    "CNPJ da Revenda": "cnpj", "Revenda": "name", "Nome da Rua": "street", "Numero Rua": "number",
    "Bairro": "bairro", "Municipio": "municipio", "Estado - Sigla": "uf", "Cep": "cep",
    "Bandeira": "bandeira", "Produto": "product", "Data da Coleta": "date", "Valor de Venda": "price",
}


_CPF = re.compile(r"(?<!\d)(?:\d{3}\.\d{3}\.\d{3}-\d{2}|\d{11})(?!\d)")


def _strip_cpf(name: str | None) -> str | None:
    return None if name is None else " ".join(_CPF.sub(" ", name).split())


def read_prices(path: Path) -> pl.DataFrame:
    df = _csv(path, list(_PRICE_COLS))
    df = df.select(list(_PRICE_COLS)).rename(_PRICE_COLS)
    df = df.with_columns(
        _cnpj("cnpj"),
        pl.col("name").map_elements(_strip_cpf, return_dtype=pl.String),  # MEI names can embed the owner's CPF
        pl.col("product").map_elements(canonical_product, return_dtype=pl.String),
        pl.col("date").str.strip_chars().str.to_date("%d/%m/%Y", strict=False),
        pl.col("price").map_elements(br_float, return_dtype=pl.Float64),
    )
    return df.filter(pl.col("product").is_not_null() & pl.col("price").is_not_null())


def read_inspections(path: Path) -> pl.DataFrame:
    need = ["UF", "Município", "CNPJ/CPF", "Segmento Fiscalizado", "DATA DO DF", "Número do Documento",
            "Procedimento de Fiscalização", "Resultado"]
    df = pl.read_excel(path, infer_schema_length=0)  # all columns as strings
    df = _check(df.cast(pl.String), need, path)
    # xlsx may hand back a date, a datetime string or d/m/Y text
    d = pl.col("DATA DO DF").str.slice(0, 10)
    df = df.with_columns(
        _cnpj("CNPJ/CPF").alias("cnpj"),
        pl.coalesce(d.str.to_date("%Y-%m-%d", strict=False), d.str.to_date("%d/%m/%Y", strict=False)).alias("date"),
        pl.col("Número do Documento").str.replace(r"\.0$", "").alias("doc"),
    )
    return (
        df.filter((pl.col("Segmento Fiscalizado") == "Revenda de Combustíveis") & pl.col("cnpj").is_not_null())
        .select(
            "cnpj", "date", "doc",
            pl.col("Procedimento de Fiscalização").alias("procedure"),
            pl.col("Resultado").alias("result"),
            pl.col("Município").alias("municipio"),
            pl.col("UF").alias("uf"),
        )
    )


def _group(raw: str | None) -> str | None:
    g = (raw or "").strip().lower()
    g = re.sub(r"^óleo\s+", "", g)
    return next((k for k in ("gasolina", "etanol", "diesel") if g.startswith(k)), None)


def read_pmqc(path: Path) -> pl.DataFrame:
    need = ["DataColeta", "IdNumeric", "GrupoProduto", "Produto", "CnpjPosto", "Ensaio", "Conforme",
            "Município", "Uf"]
    df = _csv(path, need)
    return df.select(
        _cnpj("CnpjPosto").alias("cnpj"),
        pl.col("DataColeta").str.slice(0, 10).str.to_date("%Y-%m-%d", strict=False).alias("date"),
        pl.col("IdNumeric").alias("sample_id"),
        pl.col("GrupoProduto").map_elements(_group, return_dtype=pl.String).alias("group"),
        pl.col("Produto").alias("product"),
        pl.col("Ensaio").alias("test"),
        (pl.col("Conforme") == "Sim").alias("conforme"),
        pl.col("Município").alias("municipio"),
        pl.col("Uf").alias("uf"),
    )
