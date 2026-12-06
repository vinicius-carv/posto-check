import json
import re
from datetime import date

import polars as pl
import pytest

from posto_check.export import export_all, muni_id, station_record, swap_in
from posto_check.labels import SCHEMA as EV_SCHEMA

C = "11222333000181"
INSP_S = {"cnpj": pl.String, "date": pl.Date, "doc": pl.String, "procedure": pl.String, "result": pl.String,
          "municipio": pl.String, "uf": pl.String}
PMQC_S = {"cnpj": pl.String, "date": pl.Date, "sample_id": pl.String, "group": pl.String, "product": pl.String,
          "test": pl.String, "conforme": pl.Boolean, "municipio": pl.String, "uf": pl.String}


def insp(*rows):
    return pl.DataFrame([(C, d, doc, "Fiscalização", r, "X", "SP") for d, doc, r in rows], schema=INSP_S, orient="row")


def pmqc(*rows):
    return pl.DataFrame(list(rows), schema=PMQC_S, orient="row")


NO_EV = pl.DataFrame(schema=EV_SCHEMA)
NO_P = pmqc()


def latest(uf="SP", muni="SÃO PAULO", cnpj=C):
    return pl.DataFrame([{"cnpj": cnpj, "name": "POSTO A", "street": "RUA X", "number": "10", "bairro": "CENTRO",
                          "municipio": muni, "uf": uf, "cep": "0", "bandeira": "BR", "product": "gasolina",
                          "date": date(2026, 12, 1), "price": 6.19, "gap": -0.04}])


def test_station_without_record(tmp_path):
    assert station_record(C, insp(), NO_P, NO_EV) == []
    export_all(latest(), insp(), NO_P, NO_EV, tmp_path, {})
    s = json.loads((tmp_path / "m/sp-sao-paulo.json").read_text(encoding="utf-8"))["stations"][0]
    assert s["record"] == [] and s["events"] == {"count": 0, "last": None}
    assert s["address"] == "RUA X, 10 - CENTRO"


def test_record_grouped_and_sorted():
    i = insp((date(2024, 1, 5), "D1", "a"), (date(2024, 1, 5), "D1", "b"), (date(2025, 3, 1), "D2", "c"))
    rec = station_record(C, i, NO_P, NO_EV)
    assert [r["doc"] for r in rec] == ["D2", "D1"]
    assert rec[1]["results"] == ["a", "b"]


def test_event_flag_on_doc():
    i = insp((date(2024, 1, 5), "D1", "gasolina adulterada"), (date(2024, 2, 5), "D2", "ok"))
    ev = pl.DataFrame([(C, date(2024, 1, 5), "bad_fuel", "gasolina", "fisc", "D1", "x")], schema=EV_SCHEMA, orient="row")
    rec = {r["doc"]: r["event"] for r in station_record(C, i, NO_P, ev)}
    assert rec == {"D1": True, "D2": False}


def test_pmqc_grouped_and_null_group_ignored():
    p = pmqc((C, date(2024, 1, 5), "S1", "gasolina", "Gasolina C", "Teor", False, "X", "SP"),
             (C, date(2024, 1, 5), "S1", "gasolina", "Gasolina C", "Massa", True, "X", "SP"),
             (C, date(2024, 1, 6), "S2", None, "Lub", "Z", False, "X", "SP"))
    rec = station_record(C, insp(), p, NO_EV)
    assert len(rec) == 1 and rec[0]["ok"] is False and rec[0]["failed"] == ["Teor"] and rec[0]["sample"] == "S1"


def test_files_written(tmp_path):
    lt = pl.concat([latest(), latest("RJ", "SÃO PAULO", "99888777000100")])
    ev = pl.DataFrame([(C, date(2025, 3, 14), "bad_fuel", "gasolina", "fisc", "D1", "x"),
                       (C, date(2018, 1, 1), "bad_fuel", "gasolina", "fisc", "D0", "x")], schema=EV_SCHEMA, orient="row")
    export_all(lt, insp(), NO_P, ev, tmp_path, {"built": "t"})
    assert muni_id("SP", "SÃO PAULO") == "sp-sao-paulo"
    assert (tmp_path / "m/sp-sao-paulo.json").exists() and (tmp_path / "m/rj-sao-paulo.json").exists()
    idx = json.loads((tmp_path / "municipios.json").read_text(encoding="utf-8"))
    assert [m["id"] for m in idx] == ["rj-sao-paulo", "sp-sao-paulo"] and idx[0]["n_stations"] == 1
    st = json.loads((tmp_path / "m/sp-sao-paulo.json").read_text(encoding="utf-8"))["stations"][0]
    assert st["events"] == {"count": 1, "last": "2025-03-14"}
    assert json.loads((tmp_path / "meta.json").read_text()) == {"built": "t"}


def test_no_cpf_in_output(tmp_path):
    export_all(latest(), insp((date(2024, 1, 5), "D1", "r")), NO_P, NO_EV, tmp_path, {})
    for f in tmp_path.rglob("*.json"):
        assert not re.search(r"(?<!\d)\d{11}(?!\d)", f.read_text(encoding="utf-8"))


def test_swap_in_keeps_old_on_failure(tmp_path):
    out = tmp_path / "site"
    out.mkdir()
    (out / "old.txt").write_text("old")

    def boom(p):
        (p / "x").write_text("x")
        raise RuntimeError

    with pytest.raises(RuntimeError):
        swap_in(boom, out)
    assert (out / "old.txt").read_text() == "old" and not (tmp_path / "site.new").exists()
    swap_in(lambda p: (p / "n").write_text("n"), out)
    assert (out / "n").exists() and not (out / "old.txt").exists()
