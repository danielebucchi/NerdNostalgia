"""Prezzi anomali nella guida: un'inserzione da 10.000 € su una carta da pochi euro."""
from utils.price_guide import prezzo_in_evidenza, senza_anomalie

LUGIA_SECRET_WONDERS = {
    "normale": {"en": {"NM": 35064, "SP": 20063, "MP": 9132, "PL": 9132, "PO": 815},
                "it": {"NM": 1000064, "SP": 6064, "MP": 6064, "PL": 1210}},
    "reverse": {"it": {"SP": 18053, "MP": 1321}, "en": {"SP": 15065, "MP": 13279, "PL": 3711}},
}


def test_il_prezzo_segnaposto_si_scarta():
    pulita = senza_anomalie(LUGIA_SECRET_WONDERS)
    assert "NM" not in pulita["normale"]["it"] and pulita["normale"]["it"]["SP"] == 6064
    assert pulita["normale"]["en"]["NM"] == 35064
    # In evidenza (italiana NM, se no...) non c'e' piu' il 10.000 €.
    assert prezzo_in_evidenza(pulita) == 35064


def test_i_prezzi_veri_restano():
    """Neo Genesis Lugia: NM vale ~4 volte la mediana, e' vero."""
    neo = {"normale": {"it": {"NM": 50064, "SP": 25064, "MP": 10064, "PL": 7983, "PO": 6054},
                       "en": {"NM": 95064, "MP": 30064, "PL": 19064, "PO": 14565}},
           "1ed": {"it": {"MP": 89964, "PL": 89964}}}
    assert senza_anomalie(neo) == neo
    # Con meno di 3 prezzi niente mediana: si scarta solo da 1.000 € in su.
    assert senza_anomalie({"normale": {"it": {"NM": 90000, "PO": 500}}}) == {"normale": {"it": {"NM": 90000, "PO": 500}}}
    assert senza_anomalie({"normale": {"en": {"NM": 1000000}}}) == {}
