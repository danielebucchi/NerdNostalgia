"""Test su GET /api/articles/."""
import pytest

from models.db import Article, ArticleStatus, ArticleCondition


@pytest.fixture()
def seed_articles(db_session, admin_user):
    """Crea 3 articoli: 1 published, 1 draft, 1 sold."""
    items = [
        Article(
            user_id=admin_user.id,
            title="Nintendo 64 perfetto",
            description="console anni 90",
            price=120,
            condition=ArticleCondition.USED,
            status=ArticleStatus.PUBLISHED,
        ),
        Article(
            user_id=admin_user.id,
            title="Game Boy Color giallo",
            description="con scatola",
            price=80,
            condition=ArticleCondition.USED,
            status=ArticleStatus.DRAFT,
        ),
        Article(
            user_id=admin_user.id,
            title="PS2 slim nera",
            description="venduta",
            price=60,
            condition=ArticleCondition.USED,
            status=ArticleStatus.SOLD,
        ),
    ]
    for a in items:
        db_session.add(a)
    db_session.commit()
    for a in items:
        db_session.refresh(a)
    return items


def test_list_all(client, seed_articles):
    r = client.get("/api/articles/")
    assert r.status_code == 200
    body = r.json()
    assert body["total"] == 3
    assert len(body["items"]) == 3


def test_list_filter_status_published(client, seed_articles):
    r = client.get("/api/articles/?status=PUBLISHED")
    assert r.status_code == 200
    items = r.json()["items"]
    assert len(items) == 1
    assert items[0]["status"] == "PUBLISHED"
    assert "Nintendo" in items[0]["title"]


def test_list_filter_min_max_price(client, seed_articles):
    r = client.get("/api/articles/?min_price=70&max_price=100")
    assert r.status_code == 200
    items = r.json()["items"]
    titles = [i["title"] for i in items]
    assert "Game Boy Color giallo" in titles
    assert "Nintendo 64 perfetto" not in titles  # >100
    assert "PS2 slim nera" not in titles         # <70


def test_search_by_title(client, seed_articles):
    r = client.get("/api/articles/?search=nintendo")
    assert r.status_code == 200
    items = r.json()["items"]
    assert len(items) == 1
    assert "Nintendo" in items[0]["title"]


def test_search_by_description(client, seed_articles):
    """ilike funziona anche su description (case-insensitive)."""
    r = client.get("/api/articles/?search=scatola")
    assert r.status_code == 200
    items = r.json()["items"]
    assert len(items) == 1
    assert "Game Boy" in items[0]["title"]


def test_get_by_id(client, seed_articles):
    article_id = seed_articles[0].id
    r = client.get(f"/api/articles/{article_id}")
    assert r.status_code == 200
    body = r.json()
    assert body["id"] == article_id
    assert "Nintendo" in body["title"]


def test_get_by_id_not_found(client):
    r = client.get("/api/articles/99999")
    assert r.status_code == 404


def test_list_pagination(client, seed_articles):
    r = client.get("/api/articles/?skip=0&limit=2")
    body = r.json()
    assert body["total"] == 3
    assert len(body["items"]) == 2
    assert body["skip"] == 0
    assert body["limit"] == 2


# ───────────────── Rincaro di listino ─────────────────

def _make(client, admin_headers, admin_user, title, price, status="PUBLISHED"):
    return client.post(
        "/api/articles/", headers=admin_headers,
        json={
            "user_id": admin_user.id, "title": title, "price": price,
            "currency": "EUR", "condition": "USED", "status": status,
            "quantity": 1,
        },
    ).json()


def test_bulk_markup_is_a_preview_by_default(client, admin_headers, admin_user):
    """Riscrivere i prezzi di tutto il catalogo non deve poter partire per
    sbaglio: senza dry_run=false non si tocca niente."""
    art = _make(client, admin_headers, admin_user, "Carta", 10)

    r = client.post(
        "/api/articles/bulk-markup", headers=admin_headers,
        json={"percent": 3.5},
    )
    assert r.status_code == 200
    body = r.json()
    assert body["dry_run"] is True
    assert any(c["id"] == art["id"] and c["new_price"] == 10.35
               for c in body["changes"])
    # Il prezzo in DB non e' cambiato
    assert float(client.get(f"/api/articles/{art['id']}").json()["price"]) == 10.0


def test_bulk_markup_applies_when_asked(client, admin_headers, admin_user):
    art = _make(client, admin_headers, admin_user, "Console", 100)

    client.post(
        "/api/articles/bulk-markup", headers=admin_headers,
        json={"percent": 3.5, "dry_run": False},
    )
    assert float(client.get(f"/api/articles/{art['id']}").json()["price"]) == 103.5


def test_bulk_markup_leaves_sold_articles_alone(
    client, admin_headers, admin_user,
):
    """Il prezzo di un pezzo venduto e' storia, non listino."""
    sold = _make(client, admin_headers, admin_user, "Venduto", 50, status="SOLD")

    client.post(
        "/api/articles/bulk-markup", headers=admin_headers,
        json={"percent": 3.5, "dry_run": False},
    )
    assert float(client.get(f"/api/articles/{sold['id']}").json()["price"]) == 50.0


def test_bulk_markup_requires_admin(client):
    r = client.post("/api/articles/bulk-markup", json={"percent": 3.5})
    assert r.status_code == 401



def test_filter_articles_not_linked_to_marketplaces(client, db_session, admin_user):
    from models.db import Article, ArticleCondition, ArticleStatus, PersonalCard

    def art(titolo, **kw):
        a = Article(user_id=admin_user.id, title=titolo, price=5, condition=ArticleCondition.USED,
                    status=ArticleStatus.PUBLISHED, quantity=1, **kw)
        db_session.add(a)
        db_session.commit()
        return a

    nessuno = art("Nessuno")
    vinted = art("Vinted", vinted_url="https://www.vinted.it/items/123-x", vinted_item_id=123)
    ebay = art("eBay", ebay_listing_id="1234567890")
    ct = art("CardTrader", cardtrader_product_id=99)
    carta_ebay = art("Carta su eBay")
    db_session.add(PersonalCard(name="Pikachu", article_id=carta_ebay.id, ebay_listing_id="555"))
    db_session.commit()

    def titoli(filtro):
        r = client.get(f"/api/articles/?limit=100&unlinked={filtro}")
        assert r.status_code == 200
        return {a["title"] for a in r.json()["items"]}

    assert titoli("all") == {"Nessuno"}
    assert titoli("vinted") == {"Nessuno", "eBay", "CardTrader", "Carta su eBay"}
    assert titoli("ebay") == {"Nessuno", "Vinted", "CardTrader"}
    assert titoli("cardtrader") == {"Nessuno", "Vinted", "eBay", "Carta su eBay"}
    assert client.get("/api/articles/?unlinked=boh").status_code == 422


def test_list_sorted_by_price(client, seed_articles):
    def titoli(sort):
        r = client.get(f"/api/articles/?sort={sort}")
        assert r.status_code == 200
        return [a["title"] for a in r.json()["items"]]

    assert titoli("price_desc") == ["Nintendo 64 perfetto", "Game Boy Color giallo", "PS2 slim nera"]
    assert titoli("price_asc") == ["PS2 slim nera", "Game Boy Color giallo", "Nintendo 64 perfetto"]
    assert titoli("title") == ["Game Boy Color giallo", "Nintendo 64 perfetto", "PS2 slim nera"]
    assert client.get("/api/articles/?sort=boh").status_code == 422


def test_filter_cards_by_condition_and_first_edition(client, db_session, admin_user):
    def art(title, condition, first):
        db_session.add(Article(user_id=admin_user.id, title=title, price=5, status=ArticleStatus.PUBLISHED,
                               card_condition=condition, card_first_edition=first))
    art("NM 1a", "Near Mint", True)
    art("NM", "Near Mint", False)
    art("SP 1a", "Slightly Played", True)
    art("Console", None, False)
    db_session.commit()

    def titoli(qs):
        r = client.get(f"/api/articles/?{qs}")
        assert r.status_code == 200
        return {a["title"] for a in r.json()["items"]}

    assert titoli("card_condition=Near%20Mint") == {"NM 1a", "NM"}
    assert titoli("first_edition=true") == {"NM 1a", "SP 1a"}
    assert titoli("card_condition=Near%20Mint&first_edition=true") == {"NM 1a"}


def test_scan_uploaded_in_an_article_goes_on_the_mat(client, admin_headers, seed_articles):
    """Le foto fatte con lo scanner caricate a mano: come nello scanner."""
    import io
    from PIL import Image
    from utils import storage

    def carica(img):
        buf = io.BytesIO()
        img.save(buf, format="PNG")
        r = client.post(f"/api/articles/{seed_articles[0].id}/upload-image", headers=admin_headers,
                        files={"file": ("foto.png", buf.getvalue(), "image/png")})
        assert r.status_code == 200, r.text
        with Image.open(storage.path_from_internal_url(r.json()["images"][-1])) as im:
            return im.size

    scan = Image.new("RGB", (200, 280), (230, 190, 100))
    for x, y in ((0, 0), (197, 0), (0, 277), (197, 277)):   # angoli tondi sul piano nero
        for dx in range(3):
            for dy in range(3):
                scan.putpixel((x + dx, y + dy), (0, 0, 0))
    assert carica(scan)[0] > 200                                  # sul tappetino
    assert carica(Image.new("RGB", (300, 300), (150, 100, 60))) == (300, 300)  # foto normale


def test_luca_cards_are_flagged_and_filtered(client, admin_headers, db_session, admin_user):
    """Le carte di Luca: il segno si mette dalla scheda e si filtra la lista."""
    def art(title, luca):
        r = client.post("/api/articles/", headers=admin_headers, json={
            "user_id": admin_user.id, "title": title, "price": 5, "status": "PUBLISHED", "carta_luca": luca})
        assert r.status_code in (200, 201), r.text
        return r.json()["id"]
    sua = art("Pikachu di Luca", True)
    mia = art("Pikachu mio", False)
    assert client.get(f"/api/articles/{sua}").json()["carta_luca"] is True

    def titoli(qs):
        return {a["title"] for a in client.get(f"/api/articles/?{qs}").json()["items"]}
    assert titoli("carta_luca=true") == {"Pikachu di Luca"}
    assert "Pikachu di Luca" not in titoli("carta_luca=false")

    r = client.patch(f"/api/articles/{mia}", headers=admin_headers, json={"carta_luca": True})
    assert r.status_code == 200 and r.json()["carta_luca"] is True
    assert titoli("carta_luca=true") == {"Pikachu di Luca", "Pikachu mio"}


def test_filter_only_cards_and_by_expansion(client, admin_headers, db_session, admin_user):
    from models.db import Category
    carte = Category(name="Carte", slug="carte")
    db_session.add(carte)
    db_session.commit()
    pokemon = Category(name="Pokémon", slug="pokemon", parent_id=carte.id)
    giochi = Category(name="Videogiochi", slug="videogiochi")
    db_session.add_all([pokemon, giochi])
    db_session.commit()

    def art(title, **kw):
        db_session.add(Article(user_id=admin_user.id, title=title, price=5, status=ArticleStatus.PUBLISHED, **kw))
    art("Goldeen", category_id=pokemon.id, card_collection="Jungle")
    art("Vaporeon", category_id=pokemon.id, card_collection="Jungle")
    art("Charizard", category_id=pokemon.id, card_collection="Base Set")
    art("Carta senza set", category_id=carte.id)
    art("Carta senza categoria", card_collection="Fossil")
    art("Zelda", category_id=giochi.id)
    db_session.commit()

    def titoli(qs):
        r = client.get(f"/api/articles/?limit=100&{qs}")
        assert r.status_code == 200
        return {a["title"] for a in r.json()["items"]}

    assert titoli("solo_carte=true") == {"Goldeen", "Vaporeon", "Charizard", "Carta senza set", "Carta senza categoria"}
    assert titoli("card_collection=Jungle") == {"Goldeen", "Vaporeon"}

    r = client.get("/api/articles/card-collections", headers=admin_headers)
    assert r.status_code == 200
    assert r.json() == [{"name": "Base Set", "count": 1}, {"name": "Fossil", "count": 1}, {"name": "Jungle", "count": 2}]
    assert client.get("/api/articles/card-collections").status_code == 401


def test_flags_on_many_articles_at_once(client, admin_headers, db_session, admin_user):
    ids = []
    for t in ("A", "B", "C"):
        a = Article(user_id=admin_user.id, title=t, price=5, status=ArticleStatus.PUBLISHED)
        db_session.add(a)
        db_session.commit()
        ids.append(a.id)
    r = client.post("/api/articles/bulk-flags", headers=admin_headers,
                    json={"ids": ids[:2], "carta_luca": True, "cardmarket_listed": True})
    assert r.status_code == 200 and r.json()["updated"] == 2
    stato = {a["title"]: (a["carta_luca"], a["cardmarket_listed"])
             for a in client.get("/api/articles/?limit=100").json()["items"]}
    assert stato == {"A": (True, True), "B": (True, True), "C": (False, False)}
    # Solo i segni passati cambiano
    client.post("/api/articles/bulk-flags", headers=admin_headers, json={"ids": ids[:1], "carta_luca": False})
    assert client.get(f"/api/articles/{ids[0]}").json()["cardmarket_listed"] is True
    assert client.post("/api/articles/bulk-flags", json={"ids": ids, "carta_luca": True}).status_code == 401


def test_filter_reverse_cards(client, db_session, admin_user):
    for t, rev in (("Plusle reverse", True), ("Plusle", False)):
        db_session.add(Article(user_id=admin_user.id, title=t, price=3, status=ArticleStatus.PUBLISHED,
                               card_reverse=rev))
    db_session.commit()
    titoli = {a["title"] for a in client.get("/api/articles/?reverse=true").json()["items"]}
    assert titoli == {"Plusle reverse"}


def test_articles_to_fix_and_counts_per_status(client, admin_headers, db_session, admin_user):
    from models.db import Category, PersonalCard
    carte = Category(name="Carte", slug="carte")
    altro = Category(name="Videogiochi", slug="videogiochi")
    db_session.add_all([carte, altro])
    db_session.commit()
    foto = ["https://x.test/a.webp"]

    def art(title, **kw):
        dati = dict(user_id=admin_user.id, title=title, price=5, status=ArticleStatus.PUBLISHED,
                    images=foto, category_id=altro.id)
        a = Article(**{**dati, **kw})
        db_session.add(a)
        db_session.commit()
        return a
    art("A posto")
    art("Carta a posto", category_id=carte.id, card_condition="Near Mint", card_language="it")
    art("Senza foto", images=[])
    art("Senza categoria", category_id=None)
    art("Carta senza condizione", category_id=carte.id, card_language="it")
    rifiutata = art("Carta rifiutata", category_id=carte.id, card_condition="Near Mint", card_language="it")
    db_session.add(PersonalCard(name="X", article_id=rifiutata.id, cardtrader_error="04/12 10:00 — no"))
    art("Venduto senza foto", images=[], status=ArticleStatus.SOLD)
    db_session.commit()

    titoli = {a["title"] for a in client.get("/api/articles/?limit=100&da_sistemare=true&status=PUBLISHED").json()["items"]}
    # La condizione mancante no: troppe carte importate da Vinted non ce l'hanno
    assert titoli == {"Senza foto", "Senza categoria", "Carta rifiutata"}

    r = client.get("/api/articles/status-counts", headers=admin_headers)
    assert r.status_code == 200
    assert r.json()["PUBLISHED"] == 6 and r.json()["SOLD"] == 1 and r.json()["da_sistemare"] == 3
    assert client.get("/api/articles/status-counts").status_code == 401


def test_filter_articles_listed_on_a_marketplace_for_more_than_30_days(client, db_session, admin_user):
    """"Da +30 gg su ...": conta da quando l'annuncio e' stato messo, su
    ogni marketplace; un annuncio rinnovato (id nuovo) riparte. Per le carte
    della collezione CardTrader ed eBay stanno sulla carta."""
    from datetime import datetime, timedelta, timezone
    from models.db import Article, ArticleCondition, ArticleStatus, PersonalCard
    from models.db.articles import VintedStatus
    adesso = datetime.now(timezone.utc).replace(tzinfo=None)
    fa = adesso - timedelta(days=45)

    def art(titolo, **kw):
        a = Article(user_id=admin_user.id, title=titolo, price=5, condition=ArticleCondition.USED,
                    status=ArticleStatus.PUBLISHED, quantity=1, **kw)
        db_session.add(a)
        db_session.commit()
        return a

    v_vecchio = art("Vinted vecchio", vinted_status=VintedStatus.LISTED, vinted_item_id=1)
    v_nuovo = art("Vinted nuovo", vinted_status=VintedStatus.LISTED, vinted_item_id=2)
    e_vecchio = art("eBay vecchio", ebay_listing_id="111")
    ct_vecchio = art("CardTrader vecchio", cardtrader_product_id=5)
    cm_vecchio = art("Cardmarket vecchio", cardmarket_listed=True)
    carta_art = art("Carta su CardTrader")
    carta = PersonalCard(name="Pikachu", article_id=carta_art.id, cardtrader_product_id=77)
    db_session.add(carta)
    art("Mai in vendita fuori")
    db_session.commit()
    assert v_nuovo.vinted_listed_at is not None and (adesso - v_nuovo.vinted_listed_at).total_seconds() < 60
    assert carta.cardtrader_listed_at is not None
    for a, campo in ((v_vecchio, "vinted_listed_at"), (e_vecchio, "ebay_listed_at"),
                     (ct_vecchio, "cardtrader_listed_at"), (cm_vecchio, "cardmarket_listed_at")):
        setattr(a, campo, fa)
    carta.cardtrader_listed_at = fa
    db_session.commit()

    def titoli(su):
        r = client.get(f"/api/articles/?limit=100&fermo_su={su}")
        assert r.status_code == 200, r.text
        return {a["title"] for a in r.json()["items"]}

    assert titoli("vinted") == {"Vinted vecchio"}
    assert titoli("ebay") == {"eBay vecchio"}
    assert titoli("cardtrader") == {"CardTrader vecchio", "Carta su CardTrader"}
    assert titoli("cardmarket") == {"Cardmarket vecchio"}
    # Tolto e ricaricato su Vinted: annuncio nuovo, riparte da zero
    v_vecchio.vinted_item_id = 3
    db_session.commit()
    assert titoli("vinted") == set()
    assert client.get("/api/articles/?fermo_su=boh").status_code == 422


def test_vinted_price_rule_applies_to_video_games_too(client, db_session, admin_user):
    """Un videogioco a 40 € sul sito: su Vinted la stessa regola delle
    carte (+2 €, +15% della parte sopra i 15 €, all'euro sopra) = 46 €."""
    from models.db import Article, ArticleCondition, ArticleStatus
    a = Article(user_id=admin_user.id, title="Zelda Ocarina of Time N64", price=40,
                condition=ArticleCondition.USED, status=ArticleStatus.PUBLISHED, quantity=1)
    db_session.add(a)
    db_session.commit()
    assert client.get(f"/api/articles/{a.id}").json()["vinted_price_suggested"] == 46.0


def test_migliore_per_carta(client, admin_headers, admin_user, db_session):
    """Di ogni carta (espansione + numero, a parita' di prima edizione e
    reverse) solo quella in vendita nella condizione migliore; con gli altri
    filtri insieme."""
    from models.db import Article, ArticleStatus

    def carta(titolo, condizione, prezzo, stato=ArticleStatus.PUBLISHED, **kw):
        a = Article(user_id=admin_user.id, title=titolo, price=prezzo, status=stato, images=[],
                    card_collection=kw.pop("collezione", "Set Base"), card_number=kw.pop("numero", "43/102"),
                    card_condition=condizione, **kw)
        db_session.add(a)
        db_session.commit()
        return a.id

    abra_nm = carta("Abra NM", "Near Mint", 3)
    abra_ex = carta("Abra EX", "Slightly Played", 2)
    carta("Abra PO", "Poor", 1)
    carta("Abra Mint venduta", "Mint", 5, stato=ArticleStatus.SOLD)      # venduta: non vince
    abra_1ed = carta("Abra 1ª ed PO", "Poor", 9, card_first_edition=True)  # un'altra carta
    abra_en = carta("Abra EN PL", "Played", 4, card_language="EN")       # un'altra lingua: un'altra carta
    kadabra = carta("Kadabra", "Played", 2, numero="32/102")
    gioco = Article(user_id=admin_user.id, title="Zelda", price=10, status=ArticleStatus.PUBLISHED, images=[])
    db_session.add(gioco)
    db_session.commit()

    def ids(**params):
        r = client.get("/api/articles/", headers=admin_headers,
                       params={"migliore_per_carta": True, "limit": 100, **params})
        assert r.status_code == 200, r.text
        return {a["id"] for a in r.json()["items"]}, r.json()["total"]

    tutti, totale = ids()
    assert tutti == {abra_nm, abra_1ed, abra_en, kadabra, gioco.id} and totale == 5
    # La condizione non vale: la migliore si cerca fra tutte
    assert ids(card_condition="Slightly Played")[0] == tutti
    assert abra_ex not in tutti
    # Gli altri filtri si', insieme
    assert ids(status="PUBLISHED", first_edition=False)[0] == {abra_nm, abra_en, kadabra, gioco.id}
    assert ids(search="Abra")[0] == {abra_nm, abra_1ed, abra_en, kadabra}  # "Kadabra" contiene "abra"


def test_migliore_per_carta_senza_doppioni_su_vinted(client, admin_headers, admin_user, db_session):
    """Per non mettere su Vinted una carta che c'e' gia': la migliore si
    sceglie fra tutte le copie in vendita, e con "Senza Vinted" la carta
    sparisce se una qualsiasi copia e' gia' su Vinted."""
    from models.db import Article, ArticleStatus

    def carta(titolo, numero, condizione, prezzo, **kw):
        a = Article(user_id=admin_user.id, title=titolo, price=prezzo, status=ArticleStatus.PUBLISHED, images=[],
                    card_collection="Team Rocket", card_number=numero, card_language="IT",
                    card_condition=condizione, **kw)
        db_session.add(a)
        db_session.commit()
        return a.id

    # Porygon: la copia peggiore e' gia' su Vinted
    carta("Porygon PL", "48/82", "Played", 1, vinted_item_id=111, vinted_url="https://vinted.it/items/111")
    carta("Porygon NM", "48/82", "Near Mint", 3)
    # Grimer: la copia migliore e' gia' su Vinted
    carta("Grimer NM", "57/82", "Near Mint", 2, vinted_item_id=222, vinted_url="https://vinted.it/items/222")
    carta("Grimer PO", "57/82", "Poor", 1)
    # Squirtle: nessuna copia su Vinted, la migliore e' la EX
    squirtle_ex = carta("Squirtle EX", "68/82", "Slightly Played", 2)
    carta("Squirtle PL", "68/82", "Played", 1)

    r = client.get("/api/articles/", headers=admin_headers,
                   params={"migliore_per_carta": True, "unlinked": "vinted", "limit": 100})
    assert [a["id"] for a in r.json()["items"]] == [squirtle_ex]
    assert r.json()["total"] == 1


def test_link_vinted_vuol_dire_in_vendita(client, admin_headers, admin_user):
    """Col link l'annuncio c'e': lo stato diventa "in vendita" senza
    sceglierlo; tolto il link non lo e' piu'. Il venduto non lo tocca."""
    art = _make(client, admin_headers, admin_user, "Zelda Game Boy", 10)
    r = client.patch(f"/api/articles/{art['id']}/vinted", headers=admin_headers, json={
        "vinted_status": "NOT_LISTED", "vinted_url": "https://www.vinted.it/items/123-zelda"})
    assert r.status_code == 200, r.text
    assert r.json()["vinted_status"] == "LISTED"
    r = client.patch(f"/api/articles/{art['id']}/vinted", headers=admin_headers, json={
        "vinted_status": "LISTED", "vinted_url": ""})
    assert r.json()["vinted_status"] == "NOT_LISTED"
    r = client.patch(f"/api/articles/{art['id']}/vinted", headers=admin_headers, json={
        "vinted_status": "SOLD", "vinted_url": "https://www.vinted.it/items/123-zelda"})
    assert r.json()["vinted_status"] == "SOLD"
