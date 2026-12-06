import datetime as dt

import polars as pl

from posto_check.labels import events, fisc_events, load_rules, pmqc_events

RULES = load_rules()
D = dt.date(2024, 5, 2)


def _insp(rows):
    return pl.DataFrame(
        [dict(cnpj="1", date=D, doc=d, procedure=p, result=r, municipio="X", uf="RJ") for d, p, r in rows],
        schema={"cnpj": pl.String, "date": pl.Date, "doc": pl.String, "procedure": pl.String,
                "result": pl.String, "municipio": pl.String, "uf": pl.String},
    )


def test_bad_fuel_gasoline():
    ev = fisc_events(_insp([("1", "Auto de Infração",
                             "Amostra Prova de Gasolina Reprovada - percentual de etanol")]), RULES)
    assert ev.height == 1
    assert ev["kind"][0] == "bad_fuel" and ev["product"][0] == "gasolina"
    assert ev["source"][0] == "fisc" and ev["ref"][0] == "1"


def test_short_volume_no_product():
    ev = fisc_events(_insp([("2", "Auto de Interdição",
                             "Interdição por Bomba Medidora com Aferição Irregular")]), RULES)
    assert ev["kind"].to_list() == ["short_volume"] and ev["product"][0] is None


def test_paperwork_not_event():
    assert fisc_events(_insp([("3", "Auto de Infração", "LMC - Não apresentação / Apresentação em desacordo")]),
                       RULES).height == 0


def test_wrong_procedure_not_event():
    assert fisc_events(_insp([("4", "Notificação", "Amostra Prova de Gasolina Reprovada")]), RULES).height == 0


def test_dedup_by_doc():
    r = ("5", "Auto de Infração", "Amostra Prova de Gasolina Reprovada")
    assert fisc_events(_insp([r, r]), RULES).height == 1


def _pmqc(rows):
    return pl.DataFrame(
        [dict(cnpj="1", date=D, sample_id=s, group=g, product="p", test=t, conforme=c, municipio="X", uf="RJ")
         for s, g, t, c in rows],
        schema={"cnpj": pl.String, "date": pl.Date, "sample_id": pl.String, "group": pl.String,
                "product": pl.String, "test": pl.String, "conforme": pl.Boolean,
                "municipio": pl.String, "uf": pl.String},
    )


def test_pmqc_one_event_per_failed_sample():
    ev = pmqc_events(_pmqc([("a", "gasolina", "Etanol", True), ("a", "gasolina", "Massa", False),
                            ("a", "gasolina", "Octanagem", False), ("b", "etanol", "pH", True),
                            ("c", None, "x", False)]))
    assert ev.height == 1
    assert ev["kind"][0] == "pmqc_fail" and ev["product"][0] == "gasolina" and ev["ref"][0] == "a"
    assert "Massa" in ev["detail"][0] and "Octanagem" in ev["detail"][0]


def test_events_concat():
    ev = events(_insp([("1", "Auto de Infração", "Amostra Prova de Etanol Reprovada")]),
                _pmqc([("a", "gasolina", "Massa", False)]), RULES)
    assert sorted(ev["source"].to_list()) == ["fisc", "pmqc"]


def test_lubricant_sample_not_event():
    assert fisc_events(_insp([("6", "Auto de Infração", "Amostra Prova de Lubrificante Reprovada - viscosidade")]),
                       RULES).height == 0


def test_interdicao_fora_das_especificacoes():
    ev = fisc_events(_insp([("7", "Auto de Interdição",
                             "Interdição - Etanol fora das especificações - Teor de metanol")]), RULES)
    assert ev["kind"].to_list() == ["bad_fuel"] and ev["product"].to_list() == ["etanol"]


def test_earliest_product_mention_wins():
    # text names etanol too, and etanol precedes gasolina in labels.toml; gasolina is mentioned first
    ev = fisc_events(_insp([("8", "Auto de Infração",
                             "Comercializar/Armazenar Gasolina fora das especificações - percentual de Etanol")]),
                     RULES)
    assert ev["product"].to_list() == ["gasolina"]
