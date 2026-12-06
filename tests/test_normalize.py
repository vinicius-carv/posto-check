import zipfile
from datetime import date
from pathlib import Path

import polars as pl
import pytest

from posto_check.normalize import SchemaError, read_inspections, read_pmqc, read_prices

FIX = Path(__file__).parent / "fixtures"


def test_prices_utf8bom():
    df = read_prices(FIX / "prices_utf8bom.csv")
    assert df.height == 6
    assert df["cnpj"][0] == "08220930000162"
    assert df["price"].dtype == pl.Float64
    assert df["date"].dtype == pl.Date
    assert df["date"][0] == date(2025, 11, 3)


def test_prices_latin1():
    assert "SÃO PAULO" in read_prices(FIX / "prices_latin1.csv")["municipio"].to_list()


def test_prices_zip(tmp_path):
    z = tmp_path / "p.zip"
    with zipfile.ZipFile(z, "w") as f:
        f.write(FIX / "prices_utf8bom.csv", "p.csv")
    assert read_prices(z).height == 6


def test_prices_missing_column_raises(tmp_path):
    p = tmp_path / "p.csv"
    text = (FIX / "prices_utf8bom.csv").read_text(encoding="utf-8-sig").replace("Valor de Venda", "X")
    p.write_text(text, encoding="utf-8")
    with pytest.raises(SchemaError, match="Valor de Venda"):
        read_prices(p)


def test_inspections_cnpj_zero_and_cpf_drop(tmp_path):
    cols = ["UF", "Município", "Bairro", "ENDEREÇO", "CNPJ/CPF", "Agente Econômico",
            "Segmento Fiscalizado", "DATA DO DF", "Número do Documento",
            "Procedimento de Fiscalização", "Resultado"]
    seg = "Revenda de Combustíveis"
    rows = [
        ["RJ", "RIO", "C", "R", "8220930000162", "A", seg, "2025-03-04", "123.0", "P", "Conforme"],
        ["RJ", "RIO", "C", "R", "12345678901", "B", seg, "2025-03-04", "124", "P", "Conforme"],
        ["RJ", "RIO", "C", "R", "11111111000111", "C", "Revenda de GLP", "2025-03-04", "125", "P", "Conforme"],
    ]
    p = tmp_path / "f.xlsx"
    pl.DataFrame(rows, schema=cols, orient="row").write_excel(p)
    df = read_inspections(p)
    assert df["cnpj"].to_list() == ["08220930000162"]
    assert df["doc"][0] == "123"
    assert df["date"].dtype == pl.Date


def _pmqc_zip(tmp_path, header=None):
    h = header or ("DataColeta;IdNumeric;GrupoProduto;Produto;RazaoSocialPosto;CnpjPosto;Distribuidora;"
                   "Endereço;Complemento;Bairro;Município;Latitude;Longitude;Uf;RegiaoPolitica;"
                   "Ensaio;Resultado;UnidadeEnsaio;Conforme")
    r = "2025-05-02;1;{g};P;X;08.220.930/0001-62;D;E;;B;RIO;0;0;RJ;SE;Teor;1;%;{c}"
    body = "\n".join([h, r.format(g="Gasolina", c="Sim"), r.format(g="Óleo Diesel", c="Não"),
                      r.format(g="GNV", c="Sim")])
    z = tmp_path / "pmqc.zip"
    with zipfile.ZipFile(z, "w") as f:
        f.writestr("PMQC_2025_05.csv", body.encode("utf-8-sig"))
        f.writestr("PMQC_2025_05.json", "[]")
    return z


def test_pmqc_reads_zip(tmp_path):
    df = read_pmqc(_pmqc_zip(tmp_path))
    assert set(df["group"].drop_nulls()) <= {"gasolina", "etanol", "diesel"}
    assert df["group"].to_list() == ["gasolina", "diesel", None]
    assert df["conforme"].dtype == pl.Boolean
    assert df["conforme"].to_list() == [True, False, True]
    assert df["cnpj"][0] == "08220930000162"


def test_pmqc_zip_with_many_csvs(tmp_path):
    src = _pmqc_zip(tmp_path)
    z2 = tmp_path / "year.zip"
    with zipfile.ZipFile(src) as a, zipfile.ZipFile(z2, "w") as b:
        b.writestr("2019/PMQC_2019_01.csv", a.read("PMQC_2025_05.csv"))
        b.writestr("2019/PMQC_2019_02.csv", a.read("PMQC_2025_05.csv"))
    assert read_pmqc(z2).height == 6


def test_prices_strip_cpf_from_name(tmp_path):
    src = (FIX / "prices_utf8bom.csv").read_text(encoding="utf-8-sig").splitlines()
    rows = [src[0]]
    for name in ("FULANA DE TAL 12345678901", "JOSE 123.456.789-01 LTDA", "POSTO 08220930000162 SA"):
        rows.append(src[1].replace("POSTO X", name))
    p = tmp_path / "p.csv"
    p.write_text(chr(10).join(rows), encoding="utf-8")
    assert read_prices(p)["name"].to_list() == ["FULANA DE TAL", "JOSE LTDA", "POSTO 08220930000162 SA"]
