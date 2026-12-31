"""Integration: articoli del sito su eBay (Inventory API), con le regole delle carte."""
import pytest

from models.db import Article, ArticleCondition, ArticleStatus, PersonalCard
from models.db.articles import EbayStatus


@pytest.fixture()
def ebay_finto(client, admin_headers, monkeypatch):
    """eBay collegato e configurato, che registra cosa gli si chiede."""
    from utils import ebay_client as eb
    chiamate = {"items": {}, "offers": [], "updated": [], "published": [], "withdrawn": []}
    monkeypatch.setattr(eb, "is_configured", lambda: True)
    monkeypatch.setattr(eb, "default_category_tree_id", lambda: "101")
    monkeypatch.setattr(eb, "category_suggestions", lambda tree, q: {"categorySuggestions": [
        {"category": {"categoryId": "139973", "categoryName": "Giochi"}}]})
    monkeypatch.setattr(eb, "item_aspects_for_category", lambda tree, cid: {"aspects": [
        {"localizedAspectName": "Piattaforma",
         "aspectConstraint": {"aspectRequired": True, "aspectMode": "SELECTION_ONLY"},
         "aspectValues": [{"localizedValue": "Nintendo 64"}, {"localizedValue": "Nintendo Game Boy"}]},
        {"localizedAspectName": "Marca",
         "aspectConstraint": {"aspectRequired": True, "aspectMode": "FREE_TEXT"}},
        {"localizedAspectName": "Titolo del gioco",
         "aspectConstraint": {"aspectRequired": True, "aspectMode": "FREE_TEXT"}},
        {"localizedAspectName": "Colore",
         "aspectConstraint": {"aspectRequired": False, "aspectMode": "FREE_TEXT"}},
    ]})
    monkeypatch.setattr(eb, "put_inventory_item", lambda sku, body: chiamate["items"].__setitem__(sku, body))
    monkeypatch.setattr(eb, "get_offers", lambda sku: {"offers": []})

    def crea_offerta(body):
        chiamate["offers"].append(body)
        return {"offerId": f"O{len(chiamate['offers'])}"}
    monkeypatch.setattr(eb, "create_offer", crea_offerta)
    monkeypatch.setattr(eb, "update_offer", lambda oid, body: chiamate["updated"].append((oid, body)))
    monkeypatch.setattr(eb, "publish_offer", lambda oid: chiamate["published"].append(oid) or {"listingId": "900"})
    monkeypatch.setattr(eb, "withdraw_offer", lambda oid: chiamate["withdrawn"].append(oid))
    # Le condizioni della categoria: di default eBay non dice niente.
    monkeypatch.setattr(eb, "item_condition_ids", lambda cid: [])
    client.put("/api/settings/", json={"values": {
        "ebay_fulfillment_policy_id": "F1", "ebay_payment_policy_id": "P1",
        "ebay_return_policy_id": "R1", "ebay_merchant_location_key": "casa",
        "marketplace_footer_ebay": "Spedizione Veloce\nAltri pezzi su www.nerdnostalgia.store",
    }}, headers=admin_headers)
    return chiamate


def _articolo(db_session, admin_user, **kw):
    dati = dict(
        user_id=admin_user.id, title="Super Mario 64 Nintendo 64 PAL",
        description="Cartuccia originale, testata.\nScrivimi su www.nerdnostalgia.store",
        price=20, condition=ArticleCondition.USED, status=ArticleStatus.PUBLISHED,
        images=["https://api.example.test/static/articles/1/a.webp"],
        # La categoria la sceglie chi pubblica: qui e' come se l'avesse
        # confermata (id assente = quella proposta da eBay dal titolo).
        article_metadata={"ebay_category_scelta": True},
    )
    art = Article(**{**dati, **kw})
    db_session.add(art)
    db_session.commit()
    return art


def test_article_goes_on_ebay_with_the_cards_rules(client, admin_headers, db_session, admin_user, ebay_finto):
    art = _articolo(db_session, admin_user)
    r = client.post(f"/api/articles/{art.id}/ebay/publish", headers=admin_headers)
    assert r.status_code == 200, r.text
    esito = r.json()
    # 20 / 0,89 (ripiego 11%) = 22,47; +2 e +15% oltre i 15 = 25,59 → 26
    assert esito["price_eur"] == 26.0
    assert esito["url"].endswith("/itm/900") and esito["category_id"] == "139973"

    offerta = ebay_finto["offers"][0]
    assert offerta["pricingSummary"]["price"]["value"] == "26.00"
    assert offerta["categoryId"] == "139973" and offerta["sku"] == f"NN-ART-{art.id}"
    # Niente rimandi fuori da eBay, ne' dalla descrizione ne' dal footer
    assert "nerdnostalgia.store" not in offerta["listingDescription"]
    # Il footer eBay e' per le carte dello scanner: sugli articoli no
    assert "Spedizione Veloce" not in offerta["listingDescription"]

    item = ebay_finto["items"][f"NN-ART-{art.id}"]
    assert item["condition"] == "USED_EXCELLENT"
    aspetti = item["product"]["aspects"]
    assert aspetti["Piattaforma"] == ["Nintendo 64"]  # valore ammesso che compare nel titolo
    assert aspetti["Marca"] == ["Senza marca"]
    assert aspetti["Titolo del gioco"] == ["Non applicabile"]
    assert "Colore" not in aspetti  # facoltativo: non si inventa

    db_session.refresh(art)
    assert art.ebay_status == EbayStatus.LISTED and art.ebay_listing_id == "900"
    assert art.article_metadata["ebay_category_id"] == "139973"


def test_price_written_for_ebay_keeps_the_cents(client, admin_headers, db_session, admin_user, ebay_finto):
    art = _articolo(db_session, admin_user, ebay_price=19.20)
    r = client.post(f"/api/articles/{art.id}/ebay/publish", headers=admin_headers)
    assert r.status_code == 200, r.text
    assert r.json()["price_eur"] == 19.2
    assert ebay_finto["offers"][-1]["pricingSummary"]["price"]["value"] == "19.20"


def test_republishing_updates_the_same_listing(client, admin_headers, db_session, admin_user, ebay_finto):
    art = _articolo(db_session, admin_user)
    client.post(f"/api/articles/{art.id}/ebay/publish", headers=admin_headers)
    art.price = 50
    db_session.commit()
    r = client.post(f"/api/articles/{art.id}/ebay/publish", headers=admin_headers)
    assert r.status_code == 200, r.text
    assert r.json()["action"] == "updated"
    assert len(ebay_finto["offers"]) == 1 and ebay_finto["published"] == ["O1"]
    # 50 / 0,89 = 56,18; +2 e +15% oltre i 15 = 64,36 → 65
    assert ebay_finto["updated"][-1][1]["pricingSummary"]["price"]["value"] == "65.00"


def test_sold_on_the_site_is_withdrawn_from_ebay(client, admin_headers, db_session, admin_user, ebay_finto):
    art = _articolo(db_session, admin_user)
    client.post(f"/api/articles/{art.id}/ebay/publish", headers=admin_headers)
    r = client.post(f"/api/articles/{art.id}/sell", headers=admin_headers)
    assert r.status_code == 200, r.text
    assert ebay_finto["withdrawn"] == ["O1"]
    db_session.refresh(art)
    assert art.ebay_listing_id is None and art.ebay_status == EbayStatus.NOT_LISTED


def test_deleting_the_article_withdraws_it_first(client, admin_headers, db_session, admin_user, ebay_finto):
    art = _articolo(db_session, admin_user)
    client.post(f"/api/articles/{art.id}/ebay/publish", headers=admin_headers)
    assert client.delete(f"/api/articles/{art.id}", headers=admin_headers).status_code == 204
    assert ebay_finto["withdrawn"] == ["O1"]


def test_collection_card_article_goes_through_the_scanner(client, admin_headers, db_session, admin_user, ebay_finto):
    art = _articolo(db_session, admin_user, title="Pokémon · Pikachu · Set Base 58/102 (IT, NM)")
    db_session.add(PersonalCard(name="Pikachu", quantity=1, article_id=art.id))
    db_session.commit()
    r = client.post(f"/api/articles/{art.id}/ebay/publish", headers=admin_headers)
    assert r.status_code == 400 and "scanner" in r.json()["detail"]
    anteprima = client.get(f"/api/articles/{art.id}/ebay/preview", headers=admin_headers).json()
    assert anteprima["collection_card"] and anteprima["collection_ebay_url"] is None

    # Su eBay con le varianti: il link e' quello dell'inserzione della carta
    carta = db_session.query(PersonalCard).filter(PersonalCard.article_id == art.id).one()
    carta.ebay_listing_id, carta.ebay_group_key = "800952062857", "NN-GRP-x"
    db_session.commit()
    anteprima = client.get(f"/api/articles/{art.id}/ebay/preview", headers=admin_headers).json()
    assert anteprima["collection_ebay_url"].endswith("/itm/800952062857")
    assert anteprima["collection_ebay_variations"] is True


def test_preview_shows_the_price_before_publishing(client, admin_headers, db_session, admin_user, ebay_finto):
    art = _articolo(db_session, admin_user)
    r = client.get(f"/api/articles/{art.id}/ebay/preview", headers=admin_headers)
    assert r.status_code == 200, r.text
    assert r.json()["price_eur"] == 26.0 and r.json()["listing_id"] is None


def test_price_chosen_before_publishing_wins_and_stays(client, admin_headers, db_session, admin_user, ebay_finto):
    art = _articolo(db_session, admin_user)
    assert client.get(f"/api/articles/{art.id}/ebay/preview", headers=admin_headers).json()["price_suggested"] == 26.0
    r = client.post(f"/api/articles/{art.id}/ebay/publish", json={"price": "21.50"}, headers=admin_headers)
    assert r.status_code == 200, r.text
    assert r.json()["price_eur"] == 21.5  # coi centesimi
    # Aggiornando senza dire niente resta quello scelto; con null torna il suggerito
    assert client.post(f"/api/articles/{art.id}/ebay/publish", headers=admin_headers).json()["price_eur"] == 21.5
    r = client.post(f"/api/articles/{art.id}/ebay/publish", json={"price": None}, headers=admin_headers)
    assert r.json()["price_eur"] == 26.0


def test_saving_a_new_price_updates_the_ebay_listing(client, admin_headers, db_session, admin_user, ebay_finto):
    art = _articolo(db_session, admin_user, price=7)
    client.post(f"/api/articles/{art.id}/ebay/publish", headers=admin_headers)
    r = client.patch(f"/api/articles/{art.id}", json={"price": "10.00"}, headers=admin_headers)
    assert r.status_code == 200, r.text
    # 10 / 0,89 = 11,24, +2 → 14
    assert ebay_finto["updated"][-1][1]["pricingSummary"]["price"]["value"] == "14.00"


def test_saving_without_changes_for_ebay_leaves_the_listing_alone(client, admin_headers, db_session, admin_user,
                                                                  ebay_finto):
    art = _articolo(db_session, admin_user)
    client.post(f"/api/articles/{art.id}/ebay/publish", headers=admin_headers)
    client.patch(f"/api/articles/{art.id}", json={"cost": "3.00"}, headers=admin_headers)
    assert ebay_finto["updated"] == []


def _come_carta_singola(db_session, art):
    from utils import card_listing as cl
    art.article_metadata = {"ebay_category_id": cl.EBAY_CATEGORIA_CARTE, "ebay_category_name": "GCC: carte singole",
                            "ebay_category_scelta": True}
    db_session.commit()


def test_card_condition_is_read_from_the_title(client, admin_headers, db_session, admin_user, ebay_finto):
    art = _articolo(db_session, admin_user, title="Venusaur 15 base set poor pokemon", description="")
    _come_carta_singola(db_session, art)
    r = client.post(f"/api/articles/{art.id}/ebay/publish", headers=admin_headers)
    assert r.status_code == 200, r.text
    item = ebay_finto["items"][f"NN-ART-{art.id}"]
    assert item["conditionDescriptors"][0]["values"] == ["400017"]  # Poor, non Near Mint


def test_card_without_condition_is_not_published_as_near_mint(client, admin_headers, db_session, admin_user,
                                                                ebay_finto):
    art = _articolo(db_session, admin_user, title="Dragonite holo fossil", description="")
    _come_carta_singola(db_session, art)
    r = client.post(f"/api/articles/{art.id}/ebay/publish", headers=admin_headers)
    assert r.status_code == 400 and "condizione" in r.json()["detail"]
    assert ebay_finto["offers"] == []


def test_ebay_title_can_differ_from_the_site(client, admin_headers, db_session, admin_user, ebay_finto):
    art = _articolo(db_session, admin_user)
    titolo = "Super Mario 64 Nintendo 64 PAL ITA cartuccia originale"
    r = client.post(f"/api/articles/{art.id}/ebay/publish", json={"title": titolo}, headers=admin_headers)
    assert r.status_code == 200, r.text
    assert ebay_finto["items"][f"NN-ART-{art.id}"]["product"]["title"] == titolo
    db_session.refresh(art)
    assert art.title == "Super Mario 64 Nintendo 64 PAL"  # il sito non cambia
    anteprima = client.get(f"/api/articles/{art.id}/ebay/preview", headers=admin_headers).json()
    assert anteprima["title"] == titolo and anteprima["title_custom"]
    r = client.post(f"/api/articles/{art.id}/ebay/publish", json={"title": "x" * 81}, headers=admin_headers)
    assert r.status_code == 400


def test_ebay_category_can_be_chosen_by_hand(client, admin_headers, db_session, admin_user, ebay_finto):
    art = _articolo(db_session, admin_user)
    r = client.get(f"/api/articles/{art.id}/ebay/categories?q=nintendo 64", headers=admin_headers)
    assert r.status_code == 200 and r.json()[0]["id"] == "139973"
    r = client.put(f"/api/articles/{art.id}/ebay/category", headers=admin_headers,
                   json={"category_id": "139971", "category_name": "Console"})
    assert r.status_code == 200 and r.json()["category_id"] == "139971"
    client.post(f"/api/articles/{art.id}/ebay/publish", headers=admin_headers)
    assert ebay_finto["offers"][0]["categoryId"] == "139971"


def test_used_video_game_gets_a_condition_the_category_accepts(client, admin_headers, db_session, admin_user,
                                                               ebay_finto, monkeypatch):
    """Nei videogiochi eBay non ha piu' "Usato" (3000): errore 25021."""
    from utils import ebay_client as eb
    monkeypatch.setattr(eb, "item_condition_ids", lambda cid: [1000, 2750, 4000, 5000, 6000, 7000])
    art = _articolo(db_session, admin_user)
    assert client.post(f"/api/articles/{art.id}/ebay/publish", headers=admin_headers).status_code == 200
    assert ebay_finto["items"][f"NN-ART-{art.id}"]["condition"] == "USED_VERY_GOOD"


def test_listing_made_by_hand_is_linked_by_its_url(client, admin_headers, db_session, admin_user, ebay_finto):
    art = _articolo(db_session, admin_user)
    r = client.put(f"/api/articles/{art.id}/ebay/link", headers=admin_headers,
                   json={"url": "https://www.ebay.it/itm/zelda-ocarina/226512345678?hash=x"})
    assert r.status_code == 200, r.text
    assert r.json()["listing_id"] == "226512345678" and r.json()["linked_by_hand"] is True
    db_session.refresh(art)
    assert art.ebay_status == EbayStatus.LISTED

    # Non la gestisce l'API: niente "aggiorna" che creerebbe un'offerta orfana
    r = client.post(f"/api/articles/{art.id}/ebay/publish", headers=admin_headers)
    assert r.status_code == 400 and "a mano" in r.json()["detail"]
    assert not ebay_finto["offers"]

    # Scollegata, si pubblica da qui
    assert client.delete(f"/api/articles/{art.id}/ebay/publish", headers=admin_headers).status_code < 300
    assert not ebay_finto["withdrawn"]
    assert client.post(f"/api/articles/{art.id}/ebay/publish", headers=admin_headers).status_code == 200


def test_link_that_is_not_an_ebay_listing_is_refused(client, admin_headers, db_session, admin_user, ebay_finto):
    art = _articolo(db_session, admin_user)
    r = client.put(f"/api/articles/{art.id}/ebay/link", headers=admin_headers,
                   json={"url": "https://www.vinted.it/items/123456789"})
    assert r.status_code == 400


def test_sealed_category_needs_the_set_and_finds_the_game(db_session, admin_user, ebay_finto, monkeypatch):
    """Categoria dei prodotti sigillati: "Gioco" obbligatorio si trova dal
    titolo anche senza accento, "Set" obbligatorio non si inventa ("Non
    applicabile" eBay lo rifiuta): o c'e' nell'articolo o un errore chiaro."""
    from utils import article_ebay
    from utils import ebay_client as eb
    monkeypatch.setattr(eb, "item_aspects_for_category", lambda tree, cid: {"aspects": [
        {"localizedAspectName": "Gioco",
         "aspectConstraint": {"aspectRequired": True, "aspectMode": "FREE_TEXT"},
         "aspectValues": [{"localizedValue": "Pokémon TCG"}, {"localizedValue": "Yu-Gi-Oh! TCG"}]},
        {"localizedAspectName": "Set",
         "aspectConstraint": {"aspectRequired": True, "aspectMode": "FREE_TEXT"},
         "aspectValues": [{"localizedValue": "Generazioni"}]},
    ]})
    art = _articolo(db_session, admin_user, title="Regular set luce nera e fuoco bianco pokemon")
    import pytest
    with pytest.raises(ValueError, match="Set"):
        article_ebay._aspetti(art, "183456")
    art.card_collection = "Luce Nera e Fuoco Bianco"
    aspetti = article_ebay._aspetti(art, "183456")
    assert aspetti["Gioco"] == ["Pokémon TCG"] and aspetti["Set"] == ["Luce Nera e Fuoco Bianco"]


def test_first_publication_needs_a_chosen_category(client, admin_headers, db_session, admin_user, ebay_finto):
    """Prima pubblicazione: senza categoria scelta a mano non parte (quella
    proposta da eBay dal titolo sbagliava); scelta, si pubblica in quella."""
    art = _articolo(db_session, admin_user, article_metadata={})
    r = client.post(f"/api/articles/{art.id}/ebay/publish", headers=admin_headers)
    assert r.status_code == 400 and "categoria" in r.json()["detail"]
    assert client.get(f"/api/articles/{art.id}/ebay/preview", headers=admin_headers).json()["category_chosen"] is False

    client.put(f"/api/articles/{art.id}/ebay/category", headers=admin_headers,
               json={"category_id": "139973", "category_name": "Videogiochi"})
    assert client.get(f"/api/articles/{art.id}/ebay/preview", headers=admin_headers).json()["category_chosen"] is True
    r = client.post(f"/api/articles/{art.id}/ebay/publish", headers=admin_headers)
    assert r.status_code == 200, r.text
    assert ebay_finto["offers"][-1]["categoryId"] == "139973"


def test_article_in_a_variations_listing_carries_its_changes_to_its_entry(
        client, admin_headers, db_session, admin_user, monkeypatch):
    """La carta nata per le varianti non si vede dalla Collezione: si
    aggiorna salvando l'articolo, e la sua voce su eBay con lei."""
    from models.db import PersonalCard
    from utils import ebay_variations
    from utils.article_ebay import NOTA_DA_ARTICOLO
    art = _articolo(db_session, admin_user, title="Pokémon · Aerodactyl · Fossil 016 (IT, NM)", price=8)
    carta = PersonalCard(name="Aerodactyl", quantity=1, article_id=art.id, condition="Near Mint", list_price=8,
                         ebay_sku="NN-PC-334", ebay_offer_id="O334", ebay_listing_id="801019291265",
                         ebay_group_key="NN-GRP-x", notes=f"{NOTA_DA_ARTICOLO}{art.id} (varianti)")
    db_session.add(carta)
    db_session.commit()
    riscritte = []
    monkeypatch.setattr(ebay_variations, "stato_voci", lambda db, c: ({}, {}))
    monkeypatch.setattr(ebay_variations, "aggiorna_voce", lambda db, c, prima: riscritte.append(c.id))

    r = client.patch(f"/api/articles/{art.id}", json={"price": "11.00", "title": "Pokémon · Aerodactyl · Fossil 016 (IT, EX)"},
                     headers=admin_headers)
    assert r.status_code == 200, r.text
    db_session.refresh(carta)
    assert float(carta.list_price) == 11.0 and carta.condition == "Slightly Played"
    assert riscritte == [carta.id]
    # Il sito resta quello dell'articolo
    db_session.refresh(art)
    assert art.title.endswith("(IT, EX)")

    # Salvare senza cambiare niente per la carta non tocca eBay
    client.patch(f"/api/articles/{art.id}", json={"cost": "2.00"}, headers=admin_headers)
    assert riscritte == [carta.id]


def test_videogioco_titolo_e_descrizione_come_vinted(client, admin_headers, db_session, admin_user, ebay_finto):
    """Un videogioco con la scheda: su eBay titolo e descrizione di Vinted
    (nome e piattaforma, niente PAL ne' "completo" nel titolo) e nessun
    segno speciale del sito ("·", "—")."""
    art = _articolo(db_session, admin_user, title="PlayStation 3 · Need for Speed The Run (PAL, completo)",
                    description="Need for Speed The Run — PlayStation 3\n\nRegione: PAL (europea)",
                    game_title="Need for Speed The Run", game_platform="PlayStation 3", game_region="PAL",
                    game_completeness="completo")
    r = client.post(f"/api/articles/{art.id}/ebay/publish", headers=admin_headers)
    assert r.status_code == 200, r.text
    prodotto = ebay_finto["items"][f"NN-ART-{art.id}"]["product"]
    assert prodotto["title"] == "Need for Speed The Run PlayStation 3"
    descrizione = ebay_finto["offers"][-1]["listingDescription"]
    assert "PAL, completo con manuale" in descrizione and "Testato e funzionante" in descrizione
    assert "·" not in descrizione and "—" not in descrizione
    # Il box propone quel titolo: confermarlo non lo blocca come titolo a mano
    r = client.post(f"/api/articles/{art.id}/ebay/publish", headers=admin_headers,
                    json={"price": None, "title": "Need for Speed The Run PlayStation 3"})
    assert r.status_code == 200, r.text
    db_session.refresh(art)
    assert "ebay_title" not in (art.article_metadata or {})


def test_altri_articoli_senza_segni_speciali(client, admin_headers, db_session, admin_user, ebay_finto):
    art = _articolo(db_session, admin_user, title="Funko Pop · Pikachu 353 — box perfetto")
    client.post(f"/api/articles/{art.id}/ebay/publish", headers=admin_headers)
    assert ebay_finto["items"][f"NN-ART-{art.id}"]["product"]["title"] == "Funko Pop Pikachu 353 - box perfetto"
