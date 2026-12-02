"""Yu-Gi-Oh!: dal codice stampato nel titolo al blueprint CardTrader."""
import pytest

from utils.abbina_yugioh import codice, scegli

GLAS = [
    {"id": 77639, "name": "Gladiator Beast Alexander", "version": "Super Rare", "fixed_properties": {"collector_number": "017"}},
    {"id": 77640, "name": "Gladiator Beast Alexander", "version": "Ultimate Rare", "fixed_properties": {"collector_number": "017ul"}},
    {"id": 77642, "name": "Gladiator Beast Murmillo", "version": "Rare", "fixed_properties": {"collector_number": "019"}},
]


@pytest.mark.parametrize("titolo,atteso", [
    ("Gladiatore bestia murmillo glas-it019 gladiator's assault yugioh", ("glas", "019")),
    ("Infernoid antra mp15-it203 2015 mega tin mega pack yugioh", ("mp15", "203")),
    ("Elemental hero phoenix enforcer dp05-en012 duelist pack", ("dp05", "012")),
    ("Drago Fuciliere (V.1 - Rare) RDS-IT031 rise of destiny", ("rds", "031")),
    ("Mazzo di carte Yu-Gi-Oh! assortite", None),
])
def test_code_from_title(titolo, atteso):
    assert codice(titolo) == atteso


def test_single_print_is_linked():
    assert scegli(GLAS, "019", "murmillo glas-it019") == 77642


def test_rarity_in_the_title_picks_the_version():
    assert scegli(GLAS, "017", "Alexander (V.1 - Super Rare) glas-it017") == 77639
    assert scegli(GLAS, "017", "Alexander (V.2 - Ultimate Rare) glas-it017") == 77640


def test_without_rarity_the_base_print():
    assert scegli(GLAS, "017", "Gladiatore Bestia Alexander glas-it017") == 77639


def test_unknown_number_or_doubt_is_skipped():
    assert scegli(GLAS, "999", "x glas-it999") is None
    doppio = GLAS + [{"id": 1, "version": "Super Rare", "fixed_properties": {"collector_number": "017"}}]
    assert scegli(doppio, "017", "Alexander Super Rare glas-it017") is None
