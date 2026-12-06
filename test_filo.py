from scraper import _filo_titulo


def test_saca_el_numero_de_funcion():
    assert _filo_titulo("Naza | Segunda función") == "Naza"
    assert _filo_titulo("Naza | Primera Funcion") == "Naza"
    assert _filo_titulo("Naza - última función") == "Naza"


def test_no_toca_titulos_normales():
    assert _filo_titulo("Naza") == "Naza"
    assert _filo_titulo("La función de la noche") == "La función de la noche"
