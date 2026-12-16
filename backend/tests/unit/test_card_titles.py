"""Unit: titoli e ricerche delle carte della collezione."""
from models.db import PersonalCard
from utils.card_listing import ebay_title
from utils.card_pricing import ebay_sold_url


def _carta(**kw):
    base = dict(id=1, name="Charizard", printed_code="004/102", collection="Base Set",
                language="it", condition="Near Mint", game_id=5, reverse=False, first_edition=False)
    return PersonalCard(**{**base, **kw})


def test_ebay_title_says_reverse_and_first_edition_right_after_the_code():
    titolo = ebay_title(_carta(reverse=True, first_edition=True))
    assert "004/102 Reverse 1a Edizione Base Set" in titolo
    assert len(titolo) <= 80


def test_ebay_title_without_flags_is_unchanged():
    assert "Reverse" not in ebay_title(_carta())


def test_sold_search_only_looks_at_italy():
    assert "LH_PrefLoc=1" in ebay_sold_url(_carta())


def test_site_title_starts_with_the_game():
    from utils.card_listing import site_title
    assert site_title(_carta()).startswith("Pokémon · Charizard – 004/102")
    assert site_title(_carta(game_id=None)).startswith("Charizard – ")


def test_site_title_is_name_number_set_language_condition():
    """Sempre lo stesso ordine: Nome – Numero – Espansione – Lingua – Condizione."""
    from utils.card_listing import site_title
    assert site_title(_carta()) == "Pokémon · Charizard – 004/102 – Base Set – Italiano – Near Mint"
    assert site_title(_carta(condition="Poor", first_edition=True, reverse=True)).endswith(
        "– Italiano – Poor – 1ª ed. – Reverse")
    assert site_title(_carta(condition=None)).endswith("Base Set – Italiano")
    # Senza numero e senza espansione non restano lineette vuote
    assert site_title(_carta(printed_code=None, collection=None, game_id=None)) == "Charizard – Italiano – Near Mint"


def test_site_title_keeps_the_game_prefix_for_packlink():
    """utils/packlink riconosce le spedizioni di sole carte da "Pokémon" in testa."""
    from utils.card_listing import site_title
    assert site_title(_carta()).startswith("Pokémon")


def test_vinted_title_is_short_lowercase_and_italian():
    from utils.card_listing import vinted_description, vinted_title
    c = _carta(name="Spearow", name_it="Spearow", collection="EX Crystal Guardians",
               collection_it="EX Guardiani dei Cristalli", printed_code="061/100")
    assert vinted_title(c) == "Spearow 61 ex guardiani dei cristalli IT pokemon near mint"
    assert vinted_description(c) == (
        "Spearow EX Guardiani dei Cristalli 061/100\nLingua: Italiano\nCondizione: Near mint")


def test_vinted_title_says_only_the_top_conditions_the_description_all():
    from utils.card_listing import vinted_description, vinted_title
    c = _carta(condition="Slightly Played")
    assert "played" not in vinted_title(c).lower()
    assert "Condizione: Excellent" in vinted_description(c)
    assert vinted_title(_carta(condition="Mint")).endswith("pokemon mint")
    assert not vinted_title(_carta(), con_condizione=False).endswith("near mint")


def test_vinted_title_keeps_letter_codes_and_flags():
    from utils.card_listing import vinted_title
    c = _carta(name="Mago Nero", printed_code="LOB-IT005", collection="Legend of Blue Eyes",
               game_id=4, reverse=True)
    assert vinted_title(c) == "Mago Nero LOB-IT005 reverse legend of blue eyes IT yu-gi-oh near mint"


def test_vinted_price_is_the_site_price_plus_two_rounded_up():
    """La regola usata su Vinted: +2..3 € sul prezzo, all'euro superiore.
    Senza articolo sul sito la base e' il prezzo della carta."""
    from decimal import Decimal
    from utils.card_listing import vinted_price

    def v(prezzo):
        return vinted_price(_carta(list_price=Decimal(prezzo)))
    assert v("2.60") == 5.0      # +2,40
    assert v("12.10") == 15.0    # +2,90
    assert v("3.00") == 5.0      # +2 esatti
    # Sopra i 15 € il ricarico cresce (+15% della parte sopra i 15), senza salti
    assert (v("15.00"), v("20.00"), v("30.00"), v("50.00"), v("100.00")) == (17.0, 23.0, 35.0, 58.0, 115.0)
    # Carte economiche: sotto 0,90 → 1 €; intorno all'euro (±0,10) → 2 €
    assert (v("0.13"), v("0.89"), v("0.90"), v("1.10")) == (1.0, 1.0, 2.0, 2.0)
    # Da 1,11 a 1,90 → 3 €, poi la regola +2 riprende senza salti
    assert (v("1.11"), v("1.20"), v("1.90"), v("1.95")) == (3.0, 3.0, 3.0, 4.0)
    assert vinted_price(_carta()) is None                    # niente prezzo: niente proposta


def test_vinted_price_starts_from_the_site_not_from_cardtrader():
    """Dusclops Poor inglese: sul sito a 2 €, su CardTrader una sola offerta
    a 14,21. Vinted parte dai 2 del sito (→ 4), non dai 14 (→ 17)."""
    from decimal import Decimal
    from models.db import Article
    from utils.card_listing import vinted_price
    carta = _carta(cardtrader_price=Decimal("14.21"), list_price=Decimal("15.25"))
    carta.article = Article(title="Dusclops", price=Decimal("2.00"))
    assert vinted_price(carta) == 4.0


def test_variations_menu_is_ordered_by_set_and_printed_number():
    from utils.ebay_variations import ordina_per_numero
    carte = [
        _carta(id=1, printed_code="102/102"),
        _carta(id=2, printed_code="4/102"),
        _carta(id=3, printed_code="033"),
        _carta(id=4, printed_code="028"),
        _carta(id=5, printed_code="004/102"),  # seconda copia del 4: dopo l'altra
    ]
    assert [c.id for c in ordina_per_numero(carte)] == [2, 5, 4, 3, 1]


def test_ebay_cheap_cards_stay_at_one_euro_below_one_with_fees():
    """Sul prezzo con le commissioni la regola di Vinted, ma sotto 1 euro
    resta 1 (non la soglia di 0,90)."""
    from utils.card_listing import EBAY_SCALINI, VINTED_SCALINI, regola_carte
    assert regola_carte(0.95, EBAY_SCALINI) == 1.0
    assert regola_carte(0.95, VINTED_SCALINI) == 2.0
    assert regola_carte(1.02, EBAY_SCALINI) == 2.0
    assert regola_carte(1.44, EBAY_SCALINI) == 3.0
    assert regola_carte(3.59, EBAY_SCALINI) == 6.0
    assert regola_carte(21.76, EBAY_SCALINI) == 25.0


def test_site_description_says_card_language_and_condition_only():
    from utils.card_listing import site_description
    testo = site_description(_carta(condition="Poor", reverse=True))
    assert testo.splitlines()[-1] == "Reverse / foil"
    assert "scansione" not in testo


def test_ebay_price_starts_from_the_site_not_from_cardtrader(monkeypatch):
    """Come Vinted: Dusclops a 2 € sul sito, 14,21 su CardTrader. Con
    l'11% di commissione: 2 / 0,89 = 2,25 → +2 → 5 €, non 19."""
    from decimal import Decimal
    from models.db import Article
    from utils import card_listing as cl
    monkeypatch.setattr(cl, "_categoria", lambda db, card: None)
    monkeypatch.setattr(cl, "marketplace_fee", lambda db, mp, cat: (Decimal("11"), Decimal("0")))
    carta = _carta(cardtrader_price=Decimal("14.21"), list_price=Decimal("15.25"))
    carta.article = Article(title="Dusclops", price=Decimal("2.00"))
    assert cl.ebay_price_auto(None, carta) == 5.0


def test_slightly_played_is_shown_as_excellent_to_buyers():
    """Il valore resta quello di CardTrader; a chi compra si mostra
    "Excellent" (EX), che vende di piu' di "Slightly Played"."""
    from utils.card_listing import ebay_title, site_description, site_title
    c = _carta(condition="Slightly Played")
    assert site_title(c).endswith("Italiano – Excellent")
    assert "Excellent" in ebay_title(c) and "Slightly" not in ebay_title(c)
    assert "Condizione: Excellent" in site_description(c)
    assert c.condition == "Slightly Played"
