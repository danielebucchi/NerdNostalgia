"""La pagina pubblica di una carta: ricerca per numero, "Scheda carta" e
prodotti correlati."""
from datetime import datetime

import pytest

from models.db import (
    Article,
    ArticleCondition,
    ArticleStatus,
    CardBlueprint,
    Category,
    PersonalCard,
    PriceGuideSet,
)


@pytest.fixture()
def negozio(db_session, admin_user):
    carte = Category(name="Carte", slug="carte")
    giochi = Category(name="Videogiochi", slug="videogiochi")
    db_session.add_all([carte, giochi])
    db_session.flush()
    poke = Category(name="Pokémon", slug="pokemon", parent_id=carte.id)
    magic = Category(name="Magic", slug="magic", parent_id=carte.id)
    db_session.add_all([poke, magic])
    db_session.flush()

    def art(titolo, cat, numero=None, esp=None, stato=ArticleStatus.PUBLISHED, **kw):
        a = Article(user_id=admin_user.id, title=titolo, price=5, condition=ArticleCondition.USED,
                    status=stato, category_id=cat.id, card_number=numero, card_collection=esp,
                    images=[], **kw)
        db_session.add(a)
        db_session.flush()
        return a

    arts = {
        # Titolo scritto a mano, senza il numero: si trova dal numero della carta
        "pikachu": art("Pikachu illustrazione speciale", poke, "005/025", "Surging Sparks",
                       card_condition="Near Mint", card_language="it", cardtrader_blueprint_id=777),
        "charizard": art("Charizard ex", poke, "223/197", "Obsidian Flames"),
        "raichu": art("Raichu", poke, "026/191", "Surging Sparks"),
        "pikachu2": art("Pikachu V", poke, "SWSH061", "Promo"),
        "bulba": art("Bulbasaur", poke, "001/165", "151"),
        "venduto": art("Pikachu venduto", poke, "058/102", "Base Set", stato=ArticleStatus.SOLD),
        "magic": art("Black Lotus", magic, "232", "Alpha"),
        "mario": art("Super Mario 64", giochi),
    }
    for nome, a in (("Pikachu", arts["pikachu"]), ("Pikachu", arts["pikachu2"]),
                    ("Pikachu", arts["venduto"]), ("Raichu", arts["raichu"])):
        db_session.add(PersonalCard(name=nome, game_id=5, language="it", condition="Near Mint",
                                    article_id=a.id, images=[]))
    db_session.add(CardBlueprint(id=777, game_id=5, expansion_id=1, name="Pikachu",
                                 version="Illustration Rare | 005/025", collector_number="005"))
    db_session.add(PriceGuideSet(id=1, slug="scintille-folgoranti", name_en="Surging Sparks",
                                 name_it="Scintille Folgoranti", updated_at=datetime(2026, 1, 1)))
    db_session.commit()
    return arts


def _titoli(r):
    assert r.status_code == 200, r.text
    return {a["title"] for a in r.json()["items"]}


@pytest.mark.parametrize("cerca, attesi", [
    ("005/025", {"Pikachu illustrazione speciale"}),
    ("5/25", {"Pikachu illustrazione speciale"}),        # senza gli zeri
    ("223/197", {"Charizard ex"}),
    ("223", {"Charizard ex"}),                           # solo il numero
    ("#26", {"Raichu"}),
    ("swsh061", {"Pikachu V"}),
])
def test_catalog_finds_cards_by_number(client, negozio, cerca, attesi):
    assert _titoli(client.get("/api/articles/catalog", params={"search": cerca})) == attesi


def test_card_number_does_not_match_the_wrong_total(client, negozio):
    assert _titoli(client.get("/api/articles/catalog", params={"search": "223/198"})) == set()


def test_search_suggestions_find_cards_by_number_too(client, negozio):
    """La tendina della ricerca (SearchBox) usa l'elenco articoli."""
    r = client.get("/api/articles/", params={"status": "PUBLISHED", "search": "5/25"})
    assert _titoli(r) == {"Pikachu illustrazione speciale"}
    r = client.get("/api/articles/", params={"status": "PUBLISHED", "search": "223/197"})
    assert _titoli(r) == {"Charizard ex"}


def test_card_page_has_the_card_details(client, negozio):
    d = client.get(f"/api/articles/{negozio['pikachu'].id}").json()["card_details"]
    assert d == {
        "gioco": "Pokémon", "nome": "Pikachu", "numero": "005/025",
        "espansione": "Scintille Folgoranti", "espansione_en": "Surging Sparks",
        "rarita": "Illustration Rare", "lingua": "it", "condizione": "Near Mint",
    }


def test_card_details_only_what_is_known_and_only_for_cards(client, negozio):
    d = client.get(f"/api/articles/{negozio['magic'].id}").json()["card_details"]
    assert d == {"gioco": "Magic", "numero": "232", "espansione": "Alpha"}
    assert client.get(f"/api/articles/{negozio['mario'].id}").json()["card_details"] is None


def test_related_cards_same_name_then_same_set_then_category(client, negozio):
    r = client.get(f"/api/articles/{negozio['pikachu'].id}/correlati")
    assert r.status_code == 200, r.text
    titoli = [a["title"] for a in r.json()]
    # Lo stesso Pokémon prima, poi la stessa espansione, poi le altre carte
    assert titoli[:2] == ["Pikachu V", "Raichu"]
    assert set(titoli[2:]) == {"Charizard ex", "Bulbasaur", "Black Lotus"}
    # Mai se stesso, i venduti o le altre categorie
    assert "Pikachu illustrazione speciale" not in titoli
    assert "Pikachu venduto" not in titoli and "Super Mario 64" not in titoli


def test_related_for_other_articles_is_the_same_category(client, negozio, db_session, admin_user):
    giochi = db_session.query(Category).filter(Category.slug == "videogiochi").one()
    db_session.add(Article(user_id=admin_user.id, title="Zelda", price=30, condition=ArticleCondition.USED,
                           status=ArticleStatus.PUBLISHED, category_id=giochi.id, images=[]))
    db_session.commit()
    r = client.get(f"/api/articles/{negozio['mario'].id}/correlati?limit=4")
    assert [a["title"] for a in r.json()] == ["Zelda"]
    assert client.get("/api/articles/999999/correlati").status_code == 404
