from datetime import date, timedelta

import polars as pl
import pytest

from posto_check import evaluate as ev_mod
from posto_check.evaluate import bucket, decide, outcomes, rate_table, station_features, versions

D0, D1 = date(2024, 1, 1), date(2024, 12, 31)
O0, O1 = date(2025, 1, 1), date(2025, 12, 31)


def test_bucket_edges():
    assert bucket(-0.10) == "le_m10"
    assert bucket(-0.0999) == "m10_m5"
    assert bucket(-0.05) == "m10_m5"
    assert bucket(0.05) == "m5_p5"
    assert bucket(0.0501) == "gt_p5"


def _prices(cnpj, weeks, gap=-0.2):
    start = date(2024, 3, 4)
    return [
        {"cnpj": cnpj, "uf": "RJ", "municipio": "NITEROI", "bandeira": "BRANCA", "product": "gasolina",
         "date": start + timedelta(weeks=i), "week": start + timedelta(weeks=i), "gap": gap}
        for i in range(weeks)
    ]


def test_features_require_4_weeks():
    pg = pl.DataFrame(_prices("A", 3) + _prices("B", 4))
    f = station_features(pg, D0, D1)
    assert f["cnpj"].to_list() == ["B"]
    row = f.row(0, named=True)
    assert row["bucket"] == "le_m10" and row["branca"] and row["n_weeks"] == 4 and row["n_products"] == 1


EV_SCHEMA = {"cnpj": pl.String, "date": pl.Date, "kind": pl.String, "product": pl.String}
INSP_SCHEMA = {"cnpj": pl.String, "date": pl.Date}
PMQC_SCHEMA = {"cnpj": pl.String, "date": pl.Date, "sample_id": pl.String, "group": pl.String, "conforme": pl.Boolean}


def _ev(rows):
    return pl.DataFrame(rows, schema=EV_SCHEMA, orient="row")


def _empty(schema):
    return pl.DataFrame(schema=schema)


def test_outcome_window_excludes_feature_period():
    ev = _ev([("A", date(2024, 6, 1), "short_volume", None)])
    out = outcomes(ev, _empty(INSP_SCHEMA), _empty(PMQC_SCHEMA), O0, O1)
    a = out.filter(pl.col("cnpj") == "A")
    assert a.is_empty() or not a["ev_main"][0]


def test_ev_main_ignores_etanol_bad_fuel():
    ev = _ev([("A", date(2025, 6, 1), "bad_fuel", "etanol")])
    insp = pl.DataFrame([("A", date(2025, 6, 1))], schema=INSP_SCHEMA, orient="row")
    out = outcomes(ev, insp, _empty(PMQC_SCHEMA), O0, O1).row(0, named=True)
    assert not out["ev_main"] and out["ev_any"] and out["looked_at"] and not out["pmqc_gas_sampled"]


def test_pmqc_gasoline_columns_and_missing_stations():
    pmqc = pl.DataFrame([("A", date(2025, 2, 1), "1", "gasolina", False),
                         ("A", date(2025, 2, 1), "1", "gasolina", True),
                         ("B", date(2025, 2, 1), "2", None, False)], schema=PMQC_SCHEMA, orient="row")
    out = outcomes(_ev([]), _empty(INSP_SCHEMA), pmqc, O0, O1)
    a = out.filter(pl.col("cnpj") == "A").row(0, named=True)
    assert a["pmqc_gas_sampled"] and a["pmqc_gas_fail"] and a["looked_at"]
    feat = pl.DataFrame({"cnpj": ["A", "Z"], "bucket": ["m5_p5", "m5_p5"], "uf": "RJ", "municipio": "NITEROI"})
    v = versions(feat, out)
    ref = next(r for r in v["c"] if r["bucket"] == "m5_p5")
    assert ref["n"] == 1 and ref["events"] == 1  # Z has no rows: all False, not in (c)
    assert next(r for r in v["a"] if r["bucket"] == "m5_p5")["n"] == 2


def _df(counts):
    rows = []
    for b, (n, k) in counts.items():
        rows += [{"bucket": b, "y": i < k} for i in range(n)]
    return pl.DataFrame(rows)


def test_rate_table_known_rr():
    t = {r["bucket"]: r for r in rate_table(_df({"le_m10": (100, 10), "m5_p5": (100, 5)}), "y")}
    le = t["le_m10"]
    assert (le["n"], le["events"]) == (100, 10)
    assert le["rr"] == pytest.approx(2.0)
    assert le["rr_lo"] < 2 < le["rr_hi"]
    assert t["m10_m5"]["n"] == 0 and t["m10_m5"]["rr"] is None


def test_rr_none_when_reference_zero():
    t = {r["bucket"]: r for r in rate_table(_df({"le_m10": (50, 5), "m5_p5": (50, 0)}), "y")}
    assert t["le_m10"]["rr"] is None and t["le_m10"]["rr_lo"] is None and t["le_m10"]["rr_hi"] is None


def test_zero_event_bucket_has_no_ci():
    t = {r["bucket"]: r for r in rate_table(_df({"le_m10": (12, 0), "m5_p5": (100, 5)}), "y")}
    assert t["le_m10"]["rr"] == 0 and t["le_m10"]["rr_lo"] is None and t["le_m10"]["rr_hi"] is None
    assert "| le_m10 | 12 | 0 | 0.0% | 0.00 | — |" in ev_mod._table(list(t.values()))


def test_by_uf_composition():
    df = pl.DataFrame({"bucket": ["le_m10"] * 4 + ["m5_p5"], "uf": ["SP", "SP", "RJ", "SP", "MG"],
                       "municipio": ["A", "B", "C", "A", "D"], "y": [True, False, True, False, True]})
    assert ev_mod.by_uf(df, "y") == [{"uf": "SP", "stations": 3, "events": 1, "municipalities": 2},
                                     {"uf": "RJ", "stations": 1, "events": 1, "municipalities": 1}]


def _comp(**k):
    return [{"uf": u, "stations": n, "events": 0, "municipalities": 1} for u, n in k.items()]


def test_scope_ufs():
    assert ev_mod.scope_ufs(_comp(SP=66)) == ["SP"]
    assert ev_mod.scope_ufs(_comp(SP=91, RJ=9)) == ["SP"]
    assert ev_mod.scope_ufs(_comp(SP=60, RJ=35, MG=5)) == ["RJ", "SP"]
    assert ev_mod.scope_ufs(_comp(SP=30, RJ=25, MG=20, PR=15, BA=10)) is None  # spread
    assert ev_mod.scope_ufs([]) is None


def _tbl(rr, lo):
    return [{"bucket": "le_m10", "n": 100, "events": 10, "rate": 0.1, "rr": rr, "rr_lo": lo, "rr_hi": rr + 1}]


def test_decide_requires_all_three():
    good, bad = _tbl(2.0, 1.3), _tbl(0.9, 0.5)
    reg_ok = {"or": 1.8, "lo": 1.2, "hi": 2.5}
    r = decide({"a": good, "b": good, "c": bad}, {"b": good, "c": bad}, {"b": reg_ok, "c": None})
    assert r["shown"] and r["version"] == "b" and r["rr"] == pytest.approx(2.0) and "ufs" not in r
    assert r["sentence"] == (
        "Entre os postos fiscalizados ou analisados no ano seguinte, os com gasolina 10% ou mais abaixo da mediana "
        "do município tiveram ocorrência de combustível fora do padrão ou bomba irregular com frequência cerca de "
        "2,0× maior (IC 95% 1,3–3,0) — ver metodologia.")

    r = decide({"a": good, "b": good, "c": bad}, {"b": bad, "c": bad}, {"b": reg_ok, "c": None})
    assert not r["shown"] and "stability" in r["reason"]

    r = decide({"a": good, "b": bad, "c": bad}, {"a": good, "b": bad, "c": bad}, {"b": reg_ok, "c": reg_ok})
    assert not r["shown"]


def test_cli_refuses_unfrozen(tmp_path):
    lab = tmp_path / "labels.toml"
    lab.write_text('frozen = ""\nprocedures = []\n[patterns]\n[product]\n', encoding="utf-8")
    with pytest.raises(SystemExit) as e:
        ev_mod.main(["--cache", str(tmp_path / "raw"), "--out", str(tmp_path / "eval"), "--labels", str(lab)])
    assert e.value.code == 2


def test_regression_recovers_effect_and_reports_failure():
    rows = []
    for uf in ("RJ", "SP"):
        for b, k in (("le_m10", 30), ("m5_p5", 10)):
            rows += [{"bucket": b, "uf": uf, "branca": i % 2 == 0, "n_products": 2 + i % 3, "y": i < k}
                     for i in range(100)]
    r = ev_mod.regression(pl.DataFrame(rows), "y")
    assert r["lo"] > 1 and not r["uf_dropped"]
    notes = []
    no_le = pl.DataFrame([x for x in rows if x["bucket"] == "m5_p5"])
    assert ev_mod.regression(no_le, "y", notes=notes) is None and notes


def test_regression_falls_back_without_uf_and_records_fit(monkeypatch):
    rows = [{"bucket": b, "uf": uf, "branca": i % 2 == 0, "n_products": 2 + i % 3, "y": i < k}
            for uf in ("RJ", "SP") for b, k in (("le_m10", 30), ("m5_p5", 10)) for i in range(100)]
    df = pl.DataFrame(rows)
    assert ev_mod.regression(df, "y")["fit"] == "bfgs with C(uf)"
    real = ev_mod._fit

    def no_uf(d, formula):
        if "C(uf)" in formula:
            raise RuntimeError("did not converge")
        return real(d, formula)

    monkeypatch.setattr(ev_mod, "_fit", no_uf)
    notes = []
    r = ev_mod.regression(df, "y", notes=notes)
    assert r["uf_dropped"] and r["fit"].startswith("bfgs without C(uf)") and "did not converge" in r["fit"]
    assert r["lo"] > 1 and len(notes) == 1


def test_decide_version_c_sentence():
    good, bad = _tbl(2.0, 1.3), _tbl(0.9, 0.5)
    reg_ok = {"or": 1.8, "lo": 1.2, "hi": 2.5}
    r = decide({"b": bad, "c": good}, {"b": bad, "c": good}, {"b": reg_ok, "c": reg_ok})
    assert r["version"] == "c" and r["sentence"].startswith("Entre os postos com gasolina analisada pelo PMQC")
    assert "amostra de gasolina fora do padrão com frequência cerca de 2,0× maior (IC 95% 1,3–3,0)" in r["sentence"]


def test_decide_scopes_single_uf_and_not_spread():
    good = _tbl(2.0, 1.3)
    reg_ok = {"or": 1.8, "lo": 1.2, "hi": 2.5}
    main = {"b": good, "c": good, "le_m10_by_uf": {"b": _comp(SP=66), "c": _comp(SP=20)}}
    r = decide(main, {"b": good, "c": good}, {"b": reg_ok})
    assert r["ufs"] == ["SP"] and r["sentence"].startswith("No estado de SP, entre os postos fiscalizados")
    main["le_m10_by_uf"]["b"] = _comp(SP=60, RJ=35, MG=5)
    r = decide(main, {"b": good, "c": good}, {"b": reg_ok})
    assert r["ufs"] == ["RJ", "SP"] and r["sentence"].startswith("Nos estados de RJ e SP, entre")
    main["le_m10_by_uf"]["b"] = _comp(SP=30, RJ=25, MG=20, PR=15, BA=10)
    r = decide(main, {"b": good, "c": good}, {"b": reg_ok})
    assert "ufs" not in r and r["sentence"].startswith("Entre os postos")
