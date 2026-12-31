"""Feed per Google Merchant Center: solo cio' che si puo' comprare adesso."""
import xml.etree.ElementTree as ET

from models.db import Article, ArticleCondition, ArticleStatus

G = "{http://base.google.com/ns/1.0}"


def _art(db, admin_user, titolo, **kw):
    base = dict(user_id=admin_user.id, title=titolo, price=12.3, condition=ArticleCondition.USED,
                status=ArticleStatus.PUBLISHED, quantity=1, images=["/static/articles/1/a.webp"])
    a = Article(**{**base, **kw})
    db.add(a)
    db.commit()
    return a


def _voci(client):
    r = client.get("/api/feeds/google.xml")
    assert r.status_code == 200 and "xml" in r.headers["content-type"]
    return {i.find(f"{G}id").text: i for i in ET.fromstring(r.text).iter("item")}


def test_only_items_that_can_be_bought_now(client, db_session, admin_user):
    ok = _art(db_session, admin_user, "Charizard Set Base 4/102")
    _art(db_session, admin_user, "Bozza", status=ArticleStatus.DRAFT)
    _art(db_session, admin_user, "Venduto", status=ArticleStatus.SOLD)
    _art(db_session, admin_user, "Senza foto", images=[])
    _art(db_session, admin_user, "Esaurito", quantity=0)
    voci = _voci(client)
    assert list(voci) == [f"nn-{ok.id}"]


def test_fields_google_needs(client, db_session, admin_user):
    a = _art(db_session, admin_user, "Super Mario 64 & co", condition=ArticleCondition.NEW,
             description="Cartuccia   originale\n con scatola", brand="Nintendo",
             images=["/static/articles/1/a.webp", "https://cdn.example.test/b.webp"])
    v = _voci(client)[f"nn-{a.id}"]
    assert v.find(f"{G}title").text == "Super Mario 64 & co"
    assert v.find(f"{G}description").text == "Cartuccia originale con scatola"
    assert v.find(f"{G}price").text == "12.30 EUR"
    assert v.find(f"{G}condition").text == "new"
    assert v.find(f"{G}availability").text == "in_stock"
    assert v.find(f"{G}brand").text == "Nintendo"
    assert v.find(f"{G}link").text.endswith(f"/articles/{a.id}-super-mario-64-co")  # come lib/slug.ts
    assert v.find(f"{G}image_link").text.startswith("http") and v.find(f"{G}image_link").text.endswith("/static/articles/1/a.webp")
    assert v.find(f"{G}additional_image_link").text == "https://cdn.example.test/b.webp"


def test_brand_falls_back_to_the_subcategory(client, db_session, admin_user):
    from models.db import Category
    carte = Category(name="Carte", slug="carte-t")
    db_session.add(carte)
    db_session.commit()
    pokemon = Category(name="Pokémon", slug="pokemon-t", parent_id=carte.id)
    db_session.add(pokemon)
    db_session.commit()
    giochi = Category(name="Giochi", slug="giochi-t", parent_id=carte.id)
    db_session.add(giochi)
    db_session.commit()
    figlia = _art(db_session, admin_user, "Pikachu", category_id=pokemon.id)
    radice = _art(db_session, admin_user, "Sfuso", category_id=carte.id)
    generica = _art(db_session, admin_user, "Zelda", category_id=giochi.id)
    voci = _voci(client)
    assert voci[f"nn-{figlia.id}"].find(f"{G}brand").text == "Pokémon"
    assert voci[f"nn-{radice.id}"].find(f"{G}brand") is None
    assert voci[f"nn-{generica.id}"].find(f"{G}brand") is None       # "Giochi" non e' una marca
