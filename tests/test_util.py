from datetime import date

from posto_check.util import br_float, canonical_product, cnpj_digits, slug, week_start


def test_cnpj_formatted_with_space():
    assert cnpj_digits(" 08.220.930/0001-62") == "08220930000162"


def test_cnpj_numeric_lost_leading_zero():
    assert cnpj_digits("8220930000162.0") == "08220930000162"


def test_cpf_dropped():
    assert cnpj_digits("12345678901") is None


def test_cnpj_none():
    assert cnpj_digits(None) is None


def test_br_float():
    assert br_float("7,19") == 7.19
    assert br_float("") is None


def test_products():
    assert canonical_product("GASOLINA ADITIVADA") == "gasolina_aditivada"
    assert canonical_product("diesel s10") == "diesel_s10"
    assert canonical_product("DIESEL") == "diesel_s500"
    assert canonical_product("GNV") is None


def test_week_start():
    assert week_start(date(2026, 12, 3)) == date(2026, 11, 30)


def test_slug():
    assert slug("São João del-Rei") == "sao-joao-del-rei"
