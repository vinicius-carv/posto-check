import re
import zipfile
from pathlib import Path

import polars as pl
import pytest

from posto_check import ingest
from posto_check.ingest import AnpBlocked
from posto_check.pipeline import run

FIX = Path(__file__).parent / "fixtures"


def _fake_fetch(url, cache, client, force=False):
    cache.mkdir(parents=True, exist_ok=True)
    dest = cache / url.rsplit("/", 1)[1]
    if url == ingest.SHPC_PAGE:
        dest.write_bytes((FIX / "shpc.html").read_bytes())
    elif url == ingest.PMQC_PAGE:
        dest.write_bytes((FIX / "pmqc.html").read_bytes())
    elif url == ingest.FISC_URL:
        cols = ["UF", "Município", "Bairro", "ENDEREÇO", "CNPJ/CPF", "Agente Econômico", "Segmento Fiscalizado",
                "DATA DO DF", "Número do Documento", "Procedimento de Fiscalização", "Resultado"]
        row = ["RJ", "RIO DE JANEIRO", "C", "R", "08220930000162", "A", "Revenda de Combustíveis", "2025-03-04",
               "1", "P", "Conforme"]
        pl.DataFrame([row], schema=cols, orient="row").write_excel(dest)
    elif url.endswith(".zip"):
        h = ("DataColeta;IdNumeric;GrupoProduto;Produto;RazaoSocialPosto;CnpjPosto;Distribuidora;Endereço;"
             "Complemento;Bairro;Município;Latitude;Longitude;Uf;RegiaoPolitica;Ensaio;Resultado;UnidadeEnsaio;Conforme")
        r = "2025-05-02;1;Gasolina;P;X;08.220.930/0001-62;D;E;;B;RIO DE JANEIRO;0;0;RJ;SE;Teor;1;%;Sim"
        with zipfile.ZipFile(dest, "w") as z:
            z.writestr("p.csv", f"{h}\n{r}".encode("utf-8-sig"))
    else:  # rolling price CSVs
        dest.write_bytes((FIX / "prices_utf8bom.csv").read_bytes().replace(b"POSTO X", b"POSTO X 12345678901"))
    return dest


def test_run_end_to_end_fixtures(tmp_path):
    out = tmp_path / "site"
    meta = run(out, tmp_path / "raw", refresh=False, fetch=_fake_fetch, results=tmp_path / "none.json")
    assert (out / "municipios.json").stat().st_size > 2
    assert meta["n_stations"] > 0 and meta["finding"] is None
    assert (out / "meta.json").exists()
    for f in out.rglob("*.json"):
        assert not re.search(r"(?<!\d)\d{11}(?!\d)", f.read_text(encoding="utf-8")), f


def test_blocked_leaves_site_untouched(tmp_path):
    out = tmp_path / "site"
    out.mkdir()
    (out / "marker.txt").write_text("x")

    def blocked(url, cache, client, force=False):
        raise AnpBlocked("403")

    with pytest.raises(AnpBlocked):
        run(out, tmp_path / "raw", refresh=False, fetch=blocked)
    assert (out / "marker.txt").exists()
