"""Le copie della stessa carta in condizioni diverse: una scheda sola nel
catalogo, con le varianti fra cui scegliere; dietro restano articoli
separati, ognuno col suo prezzo."""
import pytest

from models.db import Article, ArticleStatus, Category


@pytest.fixture(autouse=True)
def categorie(db_session):
    carte = Category(name="Carte", slug="carte", display_order=10)
    db_session.add(carte)
    db_session.flush()
    db_session.add(Category(name="Pokémon", slug="pokemon", parent_id=carte.id))
    db_session.commit()


def _carta(db, admin_user, condizione, prezzo, bp=1001, lingua="it", **kw):
    cat = db.query(Category).filter(Category.slug == "pokemon").first()
    a = Article(user_id=admin_user.id, title=f"Pokémon · Moo-Moo Milk · Neo Genesis 101 ({condizione})",
                price=prezzo, status=ArticleStatus.PUBLISHED, images=[], quantity=1,
                category_id=cat.id if cat else None, card_condition=condizione, card_language=lingua,
                cardtrader_blueprint_id=bp, **kw)
    db.add(a)
    db.commit()
    return a


def test_copie_della_stessa_carta_una_scheda(client, db_session, admin_user):
    nm = _carta(db_session, admin_user, "Near Mint", 5)
    mp = _carta(db_session, admin_user, "Moderately Played", 2)
    ex = _carta(db_session, admin_user, "Slightly Played", 3)
    inglese = _carta(db_session, admin_user, "Near Mint", 6, lingua="en")   # altra lingua: altra scheda
    altra = _carta(db_session, admin_user, "Near Mint", 4, bp=2002)
    r = client.get("/api/articles/catalog").json()
    assert r["total"] == 3
    per_id = {a["id"]: a for a in r["items"]}
    assert inglese.id in per_id and altra.id in per_id
    gruppo = next(a for a in r["items"] if a["id"] in (nm.id, mp.id, ex.id))
    assert [v["id"] for v in gruppo["variants"]] == [nm.id, ex.id, mp.id]   # dalla condizione migliore
    assert [v["price"] for v in gruppo["variants"]] == [5.0, 3.0, 2.0]
    assert per_id[altra.id]["variants"] == [] and per_id[inglese.id]["variants"] == []


def test_ordine_per_prezzo_mostra_la_piu_economica(client, db_session, admin_user):
    _carta(db_session, admin_user, "Near Mint", 5)
    mp = _carta(db_session, admin_user, "Moderately Played", 2)
    r = client.get("/api/articles/catalog?sort=price_asc").json()
    assert r["total"] == 1 and r["items"][0]["id"] == mp.id


def test_filtro_condizione_tiene_solo_le_copie_giuste(client, db_session, admin_user):
    nm = _carta(db_session, admin_user, "Near Mint", 5)
    _carta(db_session, admin_user, "Played", 1)
    r = client.get("/api/articles/catalog?category=carte&condizione_carta=Near%20Mint").json()
    assert [a["id"] for a in r["items"]] == [nm.id] and r["items"][0]["variants"] == []


def test_pagina_del_pezzo_ha_il_selettore(client, db_session, admin_user):
    nm = _carta(db_session, admin_user, "Near Mint", 5)
    mp = _carta(db_session, admin_user, "Moderately Played", 2)
    d = client.get(f"/api/articles/{mp.id}").json()
    assert [v["id"] for v in d["variants"]] == [nm.id, mp.id]
    assert [v["condition"] for v in d["variants"]] == ["Near Mint", "Moderately Played"]
    # Venduta una, l'altra resta sola: niente selettore
    db_session.get(Article, nm.id).status = ArticleStatus.SOLD
    db_session.commit()
    assert client.get(f"/api/articles/{mp.id}").json()["variants"] == []
