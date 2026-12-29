"""Inserzioni eBay attive della stessa carta: un riferimento accanto ai venduti."""
from types import SimpleNamespace

from utils import card_pricing as cp
from utils import ebay_client as eb


def _voce(titolo, prezzo, legacy="1", valuta="EUR"):
    return {"title": titolo, "price": {"value": str(prezzo), "currency": valuta}, "legacyItemId": legacy}


def test_riepilogo_senza_gradate_lotti_nostre_e_fuori_scala(monkeypatch):
    carta = SimpleNamespace(name="Charizard", printed_code="4/102", card_number=None, collection="Base Set",
                            ebay_listing_id="999")
    monkeypatch.setattr(eb, "active_items_search", lambda q, **k: [
        _voce("Charizard 4/102 Holo ITA", 450),
        _voce("Charizard 4/102 Set Base", 585.6),
        _voce("Charizard 4/102 PSA 9", 2000),                 # gradata
        _voce("Lotto 10 carte Charizard 4/102", 30),            # lotto
        _voce("Charizard 4/102 30° anniversario", 10.8),        # fuori scala: altra carta
        _voce("Charizard 4/102 nostra", 499, legacy="999"),     # la nostra inserzione
        _voce("Charizard 4/102 USA", 400, valuta="USD"),
        _voce("Charizard 4/102 Unlimited", 516.6),
    ])
    r = cp.ebay_attivi(carta)
    assert (r["count"], r["min"], r["mediana"], r["max"]) == (3, 450.0, 516.6, 585.6)
    assert "LH_BIN=1" in r["url"] and "Charizard+4%2F102" in r["url"]


def test_nessuna_inserzione(monkeypatch):
    carta = SimpleNamespace(name="X", printed_code="1/1", card_number=None, collection=None, ebay_listing_id=None)
    monkeypatch.setattr(eb, "active_items_search", lambda q, **k: [])
    assert cp.ebay_attivi(carta) is None
