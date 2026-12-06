from pathlib import Path

import httpx
import pytest

from posto_check.ingest import AnpBlocked, download, pmqc_links, price_links

FIX = Path(__file__).parent / "fixtures"


def _client(handler):
    return httpx.Client(transport=httpx.MockTransport(handler))


def test_price_links_rolling_and_monthly():
    out = price_links((FIX / "shpc.html").read_text())
    assert len(out["rolling"]) == 2
    assert (2023, 1) in out["monthly"] and (2026, 11) in out["monthly"]
    urls = out["rolling"] + [u for v in out["monthly"].values() for u in v]
    assert not any("glp" in u for u in urls)


def test_pmqc_links_since():
    got = pmqc_links((FIX / "pmqc.html").read_text(), 2019)
    assert [u.rsplit("/", 1)[1] for u in got] == ["pmqc_2025.zip", "pmqc_2026_09.zip"]


def test_download_caches(tmp_path):
    url = "https://x.test/a/f.csv"
    p = download(url, tmp_path, _client(lambda r: httpx.Response(200, content=b"abc")))

    def boom(r):
        raise AssertionError("network used")

    assert download(url, tmp_path, _client(boom)) == p
    assert p.read_bytes() == b"abc"


def test_download_force_refetches(tmp_path):
    url = "https://x.test/f.csv"
    download(url, tmp_path, _client(lambda r: httpx.Response(200, content=b"old")))
    p = download(url, tmp_path, _client(lambda r: httpx.Response(200, content=b"new")), force=True)
    assert p.read_bytes() == b"new"


def test_download_403_raises_blocked(tmp_path):
    with pytest.raises(AnpBlocked, match="VPN"):
        download("https://x.test/f.csv", tmp_path, _client(lambda r: httpx.Response(403)))
    assert list(tmp_path.iterdir()) == []


def test_download_500_raises(tmp_path):
    with pytest.raises(httpx.HTTPStatusError):
        download("https://x.test/f.csv", tmp_path, _client(lambda r: httpx.Response(500)))


def test_download_same_name_different_year(tmp_path):
    base = "https://x.test/dsan/%d/precos-diesel-gnv-01.csv"
    paths = [
        download(base % y, tmp_path, _client(lambda r, y=y: httpx.Response(200, content=str(y).encode())))
        for y in (2023, 2024)
    ]
    assert paths[0] != paths[1]
    assert [p.read_bytes() for p in paths] == [b"2023", b"2024"]
