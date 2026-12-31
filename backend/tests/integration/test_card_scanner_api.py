"""Scanner carte: dallo scan alla collezione, dalla collezione alla vendita.

CardTrader, eBay e Tesseract sono finti: mettere in vendita carte vere
mentre si prova il codice vorrebbe dire vendere carte che non esistono.
"""
import io
import itertools

import pytest
from PIL import Image

from models.db import CardBlueprint, CardScan, PersonalCard
from utils import card_index as ci
from utils.card_ocr import LetturaCarta


@pytest.fixture(autouse=True)
def mondo_finto(monkeypatch, tmp_path, db_session):
    from utils import card_ocr, cardtrader_client as ct, ebay_client as eb, storage

    # Uploads in una cartella del test, con la stessa struttura del vero
    # (uploads/<scope>/<id>/...): gli URL /static/... devono risolversi.
    monkeypatch.setattr(storage, "UPLOADS_DIR", tmp_path)
    for scope in ("scans", "articles"):
        monkeypatch.setitem(storage._SCOPES, scope, tmp_path / scope)

    monkeypatch.setattr(ct, "is_configured", lambda: True)
    monkeypatch.setattr(card_ocr, "is_available", lambda: True)
    monkeypatch.setattr(ct, "expansions_cached", lambda ttl=3600: [
        {"id": 1, "game_id": 5, "code": "ssp", "name": "Surging Sparks"},
    ])
    # La carta "letta" dallo scan
    monkeypatch.setattr(card_ocr, "read_card", lambda raw, hint=None, appreso=None: (
        Image.new("RGB", (63, 88), "white"),
        LetturaCarta(number="004", total="191", set_codes=["SSP"], language="it",
                     printed_code="004/191", name_text="Durant ex"),
    ))
    prodotti = []
    monkeypatch.setattr(ct, "suggested_price_cents", lambda bp, pos, **kw: {
        "cents": 400, "position": 2, "total": 9, "all_cents": [], "filtered": True})
    monkeypatch.setattr(ct, "create_product", lambda **kw: prodotti.append(kw) or {"resource": {"id": 777}})
    monkeypatch.setattr(ct, "delete_product", lambda pid: None)
    aggiornati = []
    monkeypatch.setattr(ct, "update_product", lambda pid, **kw: aggiornati.append((pid, kw)))
    monkeypatch.setattr(eb, "has_app_credentials", lambda: True)
    # Nomi italiani: niente rete nei test
    from utils import card_names_it as cn
    monkeypatch.setattr(cn, "cerca", lambda *a, **kw: (None, None))
    monkeypatch.setattr(cn, "set_italiani", lambda: {"surgingsparks": "Scintille Folgoranti"})
    monkeypatch.setattr(eb, "sold_items_search", lambda q, **kw: [
        {"title": f"Durant ex 004/191 #{i}", "lastSoldPrice": {"value": "6.00", "currency": "EUR"},
         "lastSoldDate": f"2026-11-{i + 1:02d}T10:00:00Z"} for i in range(12)
    ])

    db_session.add(CardBlueprint(
        id=10, game_id=5, expansion_id=1, expansion_code="ssp", expansion_name="Surging Sparks",
        name="Durant ex", collector_number="004", number_norm="4", dhash="f" * 64,
        editable="first_edition,pokemon_language:en|it,pokemon_reverse",
    ))
    # L'analisi vera scaricherebbe l'immagine da CardTrader: qui la si
    # decide a tavolino.
    from utils import card_features
    analisi = {
        "supports": {"reverse": True, "first_edition": True},
        "reverse": {"value": True, "score": 1.9},
        "first_edition": {"value": None, "score": 0.02},
        "condition": {"value": "Slightly Played", "wear_front": 0.01},
    }
    monkeypatch.setattr(card_features, "analyze", lambda *a, **kw: dict(analisi))
    db_session.commit()
    return prodotti


_N_SCAN = itertools.count(1)


def _carica(client, admin_headers, nome=None):
    """Uno scan. Nome diverso a ogni chiamata, come gli scan veri: lo stesso
    file con la stessa immagine ricaricato e' un doppione e si scarta."""
    buf = io.BytesIO()
    Image.new("RGB", (630, 880), "white").save(buf, format="PNG")
    return client.post(
        "/api/card-scanner/scans",
        files={"file": (nome or f"scan{next(_N_SCAN):03d}.png", buf.getvalue(), "image/png")},
        data={"game_id": "5"},
        headers=admin_headers,
    )


def test_language_chosen_at_upload_wins_over_ocr_and_reaches_the_card(client, admin_headers):
    """La lingua forzata nella pagina resta nello scan: la conferma, anche
    dopo un ricaricamento che l'ha dimenticata, la ritrova li'."""
    buf = io.BytesIO()
    Image.new("RGB", (630, 880), "white").save(buf, format="PNG")
    r = client.post("/api/card-scanner/scans",
                    files={"file": ("scan002.png", buf.getvalue(), "image/png")},
                    data={"game_id": "5", "language": "en"}, headers=admin_headers)
    assert r.status_code == 201, r.text
    scan = r.json()
    assert scan["ocr"]["language"] == "en"
    assert scan["ocr"]["language_read"] == "it"
    carta = client.post(f"/api/card-scanner/scans/{scan['id']}/confirm",
                        json={"blueprint_id": 10, "language": scan["ocr"]["language"], "price_now": False},
                        headers=admin_headers).json()
    assert carta["language"] == "en"


def test_asian_card_read_from_its_characters_wins_over_the_page_language(client, admin_headers, monkeypatch):
    """Sessione di carte italiane con una giapponese in mezzo: i kana sulla
    carta dicono giapponese, e vale piu' della lingua scelta nella pagina."""
    from utils import card_ocr
    monkeypatch.setattr(card_ocr, "read_card", lambda raw, hint=None, appreso=None: (
        Image.new("RGB", (63, 88), "white"),
        LetturaCarta(number="004", total="191", language="jp", printed_code="004/191"),
    ))
    buf = io.BytesIO()
    Image.new("RGB", (630, 880), "white").save(buf, format="PNG")
    r = client.post("/api/card-scanner/scans",
                    files={"file": ("scan_jp.png", buf.getvalue(), "image/png")},
                    data={"game_id": "5", "language": "it"}, headers=admin_headers)
    assert r.status_code == 201, r.text
    assert r.json()["ocr"]["language"] == "jp"


def test_condition_chosen_at_upload_wins_over_the_estimate(client, admin_headers):
    """"Conferma le sicure" dopo un ricaricamento non manda la condizione:
    vale quella forzata al caricamento, non la stima dello scan."""
    buf = io.BytesIO()
    Image.new("RGB", (630, 880), "white").save(buf, format="PNG")
    r = client.post("/api/card-scanner/scans",
                    files={"file": ("scan003.png", buf.getvalue(), "image/png")},
                    data={"game_id": "5", "condition": "Poor"}, headers=admin_headers)
    assert r.status_code == 201, r.text
    scan = r.json()
    assert scan["ocr"]["condition_forced"] == "Poor"
    carta = client.post(f"/api/card-scanner/scans/{scan['id']}/confirm",
                        json={"blueprint_id": 10, "price_now": False}, headers=admin_headers).json()
    assert carta["condition"] == "Poor"


def test_unknown_condition_at_upload_is_refused(client, admin_headers):
    buf = io.BytesIO()
    Image.new("RGB", (630, 880), "white").save(buf, format="PNG")
    r = client.post("/api/card-scanner/scans",
                    files={"file": ("scan004.png", buf.getvalue(), "image/png")},
                    data={"game_id": "5", "condition": "Rovinata"}, headers=admin_headers)
    assert r.status_code == 400


def test_scan_proposes_the_card(client, admin_headers):
    r = _carica(client, admin_headers)
    assert r.status_code == 201, r.text
    scan = r.json()
    assert scan["status"] == "PENDING"
    assert scan["candidates"][0]["blueprint_id"] == 10
    assert scan["candidates"][0]["expansion_name_it"] == "Scintille Folgoranti"
    assert scan["ocr"]["printed_code"] == "004/191"
    assert "/static/scans/" in scan["image_url"]


def test_confirmed_scan_enters_the_collection_priced(client, admin_headers, db_session):
    scan = _carica(client, admin_headers).json()
    r = client.post(f"/api/card-scanner/scans/{scan['id']}/confirm",
                    json={"blueprint_id": 10, "condition": "Near Mint"}, headers=admin_headers)
    assert r.status_code == 200, r.text
    carta = r.json()
    assert carta["name"] == "Durant ex"
    assert carta["printed_code"] == "004/191"
    assert carta["language"] == "it"
    assert carta["status"] == "IN_STOCK"
    assert float(carta["cardtrader_price"]) == 4.0
    assert float(carta["ebay_sold_avg"]) == 6.0
    assert carta["ebay_sold_count"] == 10
    # Suggerito = minimo CardTrader + 10% (fascia 1-5 €), e diventa il
    # prezzo di vendita di partenza. I venduti eBay non lo tirano su.
    assert float(carta["estimated_value"]) == 4.40
    assert float(carta["list_price"]) == 4.40

    assert db_session.get(CardScan, scan["id"]).status == "CONFIRMED"
    assert client.get("/api/card-scanner/scans", headers=admin_headers).json() == []


def test_scan_comes_with_the_analysis_of_the_top_card(client, admin_headers):
    scan = _carica(client, admin_headers).json()
    assert scan["features"]["blueprint_id"] == 10
    assert scan["features"]["reverse"]["value"] is True


def test_confirm_without_choices_uses_the_analysis(client, admin_headers):
    """Condizione stimata → quella. Reverse no, anche se l'analisi lo da'
    per sicuro: lo dice solo il nome del file (le holo di Jungle sembravano
    reverse). Prima edizione incerta → no."""
    scan = _carica(client, admin_headers).json()
    carta = client.post(f"/api/card-scanner/scans/{scan['id']}/confirm",
                        json={"blueprint_id": 10, "price_now": False}, headers=admin_headers).json()
    assert carta["reverse"] is False
    assert carta["first_edition"] is False
    assert carta["condition"] == "Slightly Played"


def test_reverse_comes_from_rev_in_the_file_name(client, admin_headers):
    scan = _carica(client, admin_headers, nome="4_rev_NM.png").json()
    assert scan["ocr"]["from_filename"]["reverse"] is True
    carta = client.post(f"/api/card-scanner/scans/{scan['id']}/confirm",
                        json={"blueprint_id": 10, "price_now": False}, headers=admin_headers).json()
    assert carta["reverse"] is True and carta["condition"] == "Near Mint"


def test_explicit_choices_win_over_the_analysis(client, admin_headers):
    scan = _carica(client, admin_headers).json()
    carta = client.post(f"/api/card-scanner/scans/{scan['id']}/confirm",
                        json={"blueprint_id": 10, "price_now": False, "reverse": False,
                              "condition": "Near Mint"}, headers=admin_headers).json()
    assert carta["reverse"] is False
    assert carta["condition"] == "Near Mint"


def test_back_scan_joins_the_photos(client, admin_headers):
    scan = _carica(client, admin_headers).json()
    buf = io.BytesIO()
    Image.new("RGB", (630, 880), "navy").save(buf, format="PNG")
    r = client.post(f"/api/card-scanner/scans/{scan['id']}/back",
                    files={"file": ("scan001_retro.png", buf.getvalue(), "image/png")},
                    headers=admin_headers)
    assert r.status_code == 200, r.text
    assert r.json()["back_image_url"]
    carta = client.post(f"/api/card-scanner/scans/{scan['id']}/confirm",
                        json={"blueprint_id": 10, "price_now": False}, headers=admin_headers).json()
    # Copertina sul cavalletto, poi fronte e retro sul tappetino
    from utils import card_sfondo, storage
    assert len(carta["images"]) == 3
    assert card_sfondo.e_copertina(storage.path_from_internal_url(carta["images"][0]))
    assert carta["images"][1:] == [scan["image_url"], r.json()["back_image_url"]]


def test_rotating_a_photo_turns_it_and_follows_the_card(client, admin_headers, db_session):
    """Il pulsante ruota: 90 gradi a ogni pressione, in un file nuovo (niente
    foto vecchia dalla cache), e la carta gia' confermata lo segue."""
    from utils import card_sfondo, storage
    scan = _carica(client, admin_headers).json()
    buf = io.BytesIO()
    Image.new("RGB", (630, 880), "navy").save(buf, format="PNG")
    client.post(f"/api/card-scanner/scans/{scan['id']}/back",
                files={"file": ("scan_retro.png", buf.getvalue(), "image/png")}, headers=admin_headers)
    carta = client.post(f"/api/card-scanner/scans/{scan['id']}/confirm",
                        json={"blueprint_id": 10, "price_now": False}, headers=admin_headers).json()
    copertina, fronte, retro = carta["images"]

    def misura(url):
        return card_sfondo.leggi_carta(storage.path_from_internal_url(url)).size

    prima = misura(fronte)
    r = client.post(f"/api/card-scanner/scans/{scan['id']}/ruota?lato=fronte", headers=admin_headers)
    assert r.status_code == 200, r.text
    nuovo = r.json()["image_url"]
    assert nuovo != fronte and misura(nuovo) == prima[::-1]
    assert not storage.path_from_internal_url(fronte).exists()

    r = client.post(f"/api/card-scanner/scans/{scan['id']}/ruota?lato=retro", headers=admin_headers)
    assert r.status_code == 200, r.text
    nuovo_retro = r.json()["back_image_url"]
    assert nuovo_retro != retro

    from models.db import PersonalCard
    db_session.expire_all()
    immagini = db_session.get(PersonalCard, carta["id"]).images
    assert immagini[1:] == [nuovo, nuovo_retro]
    assert immagini[0] != copertina
    assert card_sfondo.e_copertina(storage.path_from_internal_url(immagini[0]))

    r = client.post(f"/api/card-scanner/scans/{scan['id']}/ruota?lato=sopra", headers=admin_headers)
    assert r.status_code == 422


def test_back_uploaded_again_after_confirm_replaces_the_old_one(client, admin_headers, db_session):
    scan = _carica(client, admin_headers).json()

    def retro(colore):
        buf = io.BytesIO()
        Image.new("RGB", (630, 880), colore).save(buf, format="PNG")
        return client.post(f"/api/card-scanner/scans/{scan['id']}/back",
                           files={"file": ("scan_retro.png", buf.getvalue(), "image/png")},
                           headers=admin_headers).json()["back_image_url"]
    primo = retro("navy")
    carta = client.post(f"/api/card-scanner/scans/{scan['id']}/confirm",
                        json={"blueprint_id": 10, "price_now": False}, headers=admin_headers).json()
    secondo = retro("darkblue")
    from models.db import PersonalCard
    db_session.expire_all()
    immagini = db_session.get(PersonalCard, carta["id"]).images
    assert immagini[-1] == secondo and primo not in immagini and len(immagini) == 3


def test_back_of_a_confirmed_card_is_found_by_the_front_name(client, admin_headers, db_session):
    scan = _carica(client, admin_headers, nome="carta77.png").json()
    carta = client.post(f"/api/card-scanner/scans/{scan['id']}/confirm",
                        json={"blueprint_id": 10, "price_now": False}, headers=admin_headers).json()
    buf = io.BytesIO()
    Image.new("RGB", (630, 880), "navy").save(buf, format="PNG")
    r = client.post("/api/card-scanner/scans/back", data={"fronte": "carta77"},
                    files={"file": ("carta77_retro.png", buf.getvalue(), "image/png")}, headers=admin_headers)
    assert r.status_code == 200, r.text
    from models.db import PersonalCard
    db_session.expire_all()
    assert db_session.get(PersonalCard, carta["id"]).images[-1] == r.json()["back_image_url"]
    r = client.post("/api/card-scanner/scans/back", data={"fronte": "carta7"},
                    files={"file": ("carta7_retro.png", buf.getvalue(), "image/png")}, headers=admin_headers)
    assert r.status_code == 404


def test_dark_blue_border_of_the_back_is_not_cropped():
    """Il bordo del retro (0, 0, 70) in grigio sembra il nero dello scanner:
    il ritaglio deve tenerlo."""
    from utils.card_ocr import crop_to_card
    retro = Image.new("RGB", (630, 880), (0, 0, 70))
    retro.paste(Image.new("RGB", (500, 750), (90, 120, 200)), (65, 65))
    # Gia' rifilato dallo scanner: restano solo gli angoli neri (arrotondati)
    rifilato = retro.copy()
    for x, y in ((0, 0), (624, 0), (0, 874), (624, 874)):
        rifilato.paste(Image.new("RGB", (6, 6), (0, 0, 0)), (x, y))
    sul_piano = Image.new("RGB", (800, 1100), (3, 3, 3))
    sul_piano.paste(retro, (80, 100))
    assert crop_to_card(sul_piano).size == (630, 880)
    assert crop_to_card(rifilato).size == (630, 880)


def test_scan_cannot_be_confirmed_twice(client, admin_headers):
    scan = _carica(client, admin_headers).json()
    url = f"/api/card-scanner/scans/{scan['id']}/confirm"
    client.post(url, json={"blueprint_id": 10, "price_now": False}, headers=admin_headers)
    r = client.post(url, json={"blueprint_id": 10, "price_now": False}, headers=admin_headers)
    assert r.status_code == 409


def test_manual_ebay_prices_replace_the_api(client, admin_headers, db_session):
    scan = _carica(client, admin_headers).json()
    carta = client.post(f"/api/card-scanner/scans/{scan['id']}/confirm",
                        json={"blueprint_id": 10}, headers=admin_headers).json()
    r = client.post(f"/api/card-scanner/cards/{carta['id']}/ebay-sold",
                    json={"prices": "8,00 10 12"}, headers=admin_headers)
    assert r.status_code == 200, r.text
    assert float(r.json()["card"]["ebay_sold_avg"]) == 10.0
    # C'e' CardTrader: il suggerito resta il suo minimo + ricarico
    assert float(r.json()["card"]["estimated_value"]) == 4.40
    # Una nuova valutazione non cancella i venduti scritti a mano
    r = client.post(f"/api/card-scanner/cards/{carta['id']}/price", headers=admin_headers)
    assert r.json()["card"]["ebay_sold_source"] == "manuale"
    assert float(r.json()["card"]["ebay_sold_avg"]) == 10.0


def test_publish_on_cardtrader_at_the_chosen_price(client, admin_headers, mondo_finto):
    scan = _carica(client, admin_headers).json()
    carta = client.post(f"/api/card-scanner/scans/{scan['id']}/confirm",
                        json={"blueprint_id": 10, "price_now": False}, headers=admin_headers).json()
    client.patch(f"/api/personal-cards/{carta['id']}", json={"list_price": "4.50"}, headers=admin_headers)

    r = client.post(f"/api/card-scanner/cards/{carta['id']}/cardtrader", headers=admin_headers)
    assert r.status_code == 200, r.text
    assert r.json()["product_id"] == 777
    assert mondo_finto[0]["price_eur"] == 4.5
    assert mondo_finto[0]["language"] == "it"

    r = client.delete(f"/api/card-scanner/cards/{carta['id']}/cardtrader", headers=admin_headers)
    assert r.status_code == 200


def test_no_price_no_listing(client, admin_headers):
    scan = _carica(client, admin_headers).json()
    carta = client.post(f"/api/card-scanner/scans/{scan['id']}/confirm",
                        json={"blueprint_id": 10, "price_now": False}, headers=admin_headers).json()
    r = client.post(f"/api/card-scanner/cards/{carta['id']}/cardtrader", headers=admin_headers)
    assert r.status_code == 400
    assert "prezzo" in r.json()["detail"]


def test_ebay_needs_settings_before_publishing(client, admin_headers, monkeypatch):
    from utils import ebay_client as eb
    monkeypatch.setattr(eb, "is_configured", lambda: True)
    scan = _carica(client, admin_headers).json()
    carta = client.post(f"/api/card-scanner/scans/{scan['id']}/confirm",
                        json={"blueprint_id": 10}, headers=admin_headers).json()
    r = client.post(f"/api/card-scanner/cards/{carta['id']}/ebay", headers=admin_headers)
    assert r.status_code == 400
    assert "Impostazioni eBay" in r.json()["detail"]


def test_csv_export(client, admin_headers):
    scan = _carica(client, admin_headers).json()
    client.post(f"/api/card-scanner/scans/{scan['id']}/confirm",
                json={"blueprint_id": 10}, headers=admin_headers)
    r = client.get("/api/card-scanner/cards/export.csv", headers=admin_headers)
    assert r.status_code == 200
    righe = r.text.lstrip("﻿").splitlines()
    assert righe[0].startswith("id;nome;espansione;numero")
    assert "Durant ex;Surging Sparks;004/191;it;Slightly Played;1;;;" in righe[1]
    assert ";4,40;" in righe[1]


def test_folder_uploads_follow_the_session_chosen_in_the_page(client, admin_headers, db_session):
    """Lo script della cartella non manda il gioco: vale quello della pagina."""
    r = client.put("/api/card-scanner/session", json={"game_id": 5, "expansion_id": 1},
                   headers=admin_headers)
    assert r.status_code == 200, r.text
    buf = io.BytesIO()
    Image.new("RGB", (630, 880), "white").save(buf, format="PNG")
    r = client.post("/api/card-scanner/scans",
                    files={"file": ("carta12.jpg", buf.getvalue(), "image/jpeg")},
                    headers=admin_headers)
    assert r.status_code == 201, r.text
    assert (r.json()["game_id"], r.json()["expansion_id"]) == (5, 1)
    assert client.get("/api/card-scanner/status", headers=admin_headers).json()["session"] == \
        {"game_id": 5, "expansion_id": 1}


def test_card_can_be_deleted_with_its_scan(client, admin_headers, db_session):
    scan = _carica(client, admin_headers).json()
    carta = client.post(f"/api/card-scanner/scans/{scan['id']}/confirm",
                        json={"blueprint_id": 10}, headers=admin_headers).json()
    r = client.delete(f"/api/card-scanner/cards/{carta['id']}", headers=admin_headers)
    assert r.status_code == 204, r.text
    assert client.get("/api/card-scanner/cards", headers=admin_headers).json() == []
    assert db_session.get(CardScan, scan["id"]) is None


def test_card_on_sale_is_withdrawn_then_deleted(client, admin_headers, db_session, monkeypatch):
    from models.db import Article, ArticleStatus
    from utils import cardtrader_client as ct
    ritirate = []
    monkeypatch.setattr(ct, "delete_product", lambda pid: ritirate.append(pid))
    scan = _carica(client, admin_headers).json()
    carta = client.post(f"/api/card-scanner/scans/{scan['id']}/confirm",
                        json={"blueprint_id": 10}, headers=admin_headers).json()
    client.post(f"/api/card-scanner/cards/{carta['id']}/cardtrader", headers=admin_headers)
    art_id = client.post(f"/api/card-scanner/cards/{carta['id']}/site", headers=admin_headers).json()["article_id"]

    r = client.delete(f"/api/card-scanner/cards/{carta['id']}", headers=admin_headers)
    assert r.status_code == 204, r.text
    assert ritirate == [777]
    assert db_session.get(Article, art_id).status == ArticleStatus.ARCHIVED
    assert client.get("/api/card-scanner/cards", headers=admin_headers).json() == []


def test_card_stays_if_a_marketplace_cannot_withdraw_it(client, admin_headers, db_session, monkeypatch):
    """Cancellarla lascerebbe l'inserzione viva senza la carta: ci si ferma."""
    from utils import cardtrader_client as ct

    def giu(pid):
        raise ct.CardTraderError("CardTrader giu'", status=503)

    monkeypatch.setattr(ct, "delete_product", giu)
    scan = _carica(client, admin_headers).json()
    carta = client.post(f"/api/card-scanner/scans/{scan['id']}/confirm",
                        json={"blueprint_id": 10}, headers=admin_headers).json()
    client.post(f"/api/card-scanner/cards/{carta['id']}/cardtrader", headers=admin_headers)

    r = client.delete(f"/api/card-scanner/cards/{carta['id']}", headers=admin_headers)
    assert r.status_code == 502
    card = db_session.get(PersonalCard, carta["id"])
    db_session.refresh(card)
    assert card.cardtrader_product_id == 777


# --- sito ---------------------------------------------------------------


def _carta_confermata(client, admin_headers):
    scan = _carica(client, admin_headers).json()
    return client.post(f"/api/card-scanner/scans/{scan['id']}/confirm",
                       json={"blueprint_id": 10}, headers=admin_headers).json()


def test_card_goes_on_the_site_with_the_scan_photos(client, admin_headers, db_session):
    from models.db import Article, ArticleStatus
    carta = _carta_confermata(client, admin_headers)
    r = client.post(f"/api/card-scanner/cards/{carta['id']}/site", headers=admin_headers)
    assert r.status_code == 200, r.text
    art = db_session.get(Article, r.json()["article_id"])
    assert art.status == ArticleStatus.PUBLISHED
    assert float(art.price) == 4.40
    assert "Durant ex" in art.title and "004/191" in art.title
    # La copertina sul cavalletto e il fronte
    assert len(art.images) == 2 and all("/static/articles/" in u for u in art.images)
    assert art.card_language == "it"

    card = client.get("/api/card-scanner/cards", headers=admin_headers).json()[0]
    assert card["site_status"] == "PUBLISHED"
    # Ripubblicare aggiorna lo stesso articolo, non ne crea un altro
    client.patch(f"/api/personal-cards/{carta['id']}", json={"list_price": "7.00"}, headers=admin_headers)
    r2 = client.post(f"/api/card-scanner/cards/{carta['id']}/site", headers=admin_headers)
    assert r2.json()["article_id"] == art.id
    db_session.refresh(art)
    assert float(art.price) == 7.0


def test_withdrawn_from_the_site_is_archived_not_deleted(client, admin_headers, db_session):
    from models.db import Article, ArticleStatus
    carta = _carta_confermata(client, admin_headers)
    art_id = client.post(f"/api/card-scanner/cards/{carta['id']}/site", headers=admin_headers).json()["article_id"]
    client.delete(f"/api/card-scanner/cards/{carta['id']}/site", headers=admin_headers)
    assert db_session.get(Article, art_id).status == ArticleStatus.ARCHIVED


def test_sold_on_the_site_is_sold_in_the_collection_and_withdrawn(client, admin_headers, db_session, monkeypatch):
    from utils import cardtrader_client as ct
    ritirate = []
    monkeypatch.setattr(ct, "delete_product", lambda pid: ritirate.append(pid))
    carta = _carta_confermata(client, admin_headers)
    client.post(f"/api/card-scanner/cards/{carta['id']}/cardtrader", headers=admin_headers)
    art_id = client.post(f"/api/card-scanner/cards/{carta['id']}/site", headers=admin_headers).json()["article_id"]

    r = client.post(f"/api/articles/{art_id}/sell", headers=admin_headers)
    assert r.status_code == 200, r.text
    card = db_session.get(PersonalCard, carta["id"])
    db_session.refresh(card)
    assert card.status == "SOLD" and card.sold_platform == "sito"
    assert ritirate == [777]
    assert card.cardtrader_product_id is None


def test_collection_card_is_not_pushed_to_cardtrader_twice(client, admin_headers, db_session):
    from models.db import Article
    from utils import cardtrader_sync as cts
    carta = _carta_confermata(client, admin_headers)
    art_id = client.post(f"/api/card-scanner/cards/{carta['id']}/site", headers=admin_headers).json()["article_id"]
    esito = cts.auto_publish_if_card(db_session, db_session.get(Article, art_id))
    assert esito["status"] == "skipped"


# --- memoria ------------------------------------------------------------


def test_second_copy_is_recognised_from_the_first_confirmed_scan(client, admin_headers, db_session, monkeypatch):
    """L'OCR non legge niente e l'immagine CardTrader non somiglia: la
    prima volta si cerca a mano, la seconda la carta e' gia' nota."""
    from utils import card_ocr
    db_session.add(CardBlueprint(
        id=11, game_id=5, expansion_id=1, expansion_code="ssp", expansion_name="Surging Sparks",
        name="Scatterbug", collector_number="005", number_norm="5", dhash="0f" * 32,
        editable="pokemon_language:en|it",
    ))
    db_session.commit()
    monkeypatch.setattr(card_ocr, "read_card", lambda raw, hint=None, appreso=None: (
        Image.new("RGB", (63, 88), "white"), LetturaCarta(),
    ))
    prima = _carica(client, admin_headers).json()
    assert not any(c["blueprint_id"] == 11 for c in prima["candidates"])
    client.post(f"/api/card-scanner/scans/{prima['id']}/confirm",
                json={"blueprint_id": 11, "price_now": False}, headers=admin_headers)

    seconda = _carica(client, admin_headers).json()
    assert seconda["candidates"][0]["blueprint_id"] == 11
    assert seconda["candidates"][0]["seen_before"] == 1.0
    assert seconda["confidence"] == "alta"
    stato = client.get("/api/card-scanner/status", headers=admin_headers).json()
    assert stato["learning"]["references"] == 1


# --- conferma automatica (script giornaliero) -----------------------------


def test_sure_scan_goes_into_the_collection_by_itself(client, admin_headers, db_session):
    # L'immagine CardTrader uguale allo scan: riconoscimento davvero sicuro
    db_session.get(CardBlueprint, 10).dhash = ci.dhash(Image.new("RGB", (63, 88), "white"))
    db_session.commit()
    scan = _carica(client, admin_headers).json()
    assert scan["confidence"] == "alta"
    r = client.post(f"/api/card-scanner/scans/{scan['id']}/auto-confirm?price_now=false", headers=admin_headers)
    assert r.status_code == 200, r.text
    assert r.json()["confirmed"] is True
    assert r.json()["card"]["name"] == "Durant ex"
    # Rifarlo non crea un doppione
    r = client.post(f"/api/card-scanner/scans/{scan['id']}/auto-confirm", headers=admin_headers)
    assert r.json()["confirmed"] is False
    assert len(client.get("/api/card-scanner/cards", headers=admin_headers).json()) == 1


def test_unsure_scan_waits_for_a_person(client, admin_headers, monkeypatch):
    from utils import card_ocr
    monkeypatch.setattr(card_ocr, "read_card", lambda raw, hint=None, appreso=None: (
        Image.new("RGB", (63, 88), "white"), LetturaCarta(name_text="Durant ex"),
    ))
    scan = _carica(client, admin_headers).json()
    r = client.post(f"/api/card-scanner/scans/{scan['id']}/auto-confirm", headers=admin_headers).json()
    assert r["confirmed"] is False and "confidenza" in r["reason"]
    assert [s["id"] for s in client.get("/api/card-scanner/scans", headers=admin_headers).json()] == [scan["id"]]


def test_windows_kit_is_ready_to_install(client, admin_headers):
    import zipfile
    r = client.get("/api/card-scanner/windows-kit", headers=admin_headers)
    assert r.status_code == 200
    z = zipfile.ZipFile(io.BytesIO(r.content))
    nomi = {n.split("/", 1)[1] for n in z.namelist()}
    assert {"Installa.cmd", "Installa.ps1", "scanner_sync.py", "predefiniti.ini", "LEGGIMI.txt"} <= nomi
    # A capo Windows nei .cmd, e l'indirizzo del sito gia' scritto
    assert b"\r\n" in z.read("NerdNostalgia-Scanner/Installa.cmd")
    ini = z.read("NerdNostalgia-Scanner/predefiniti.ini").decode()
    assert "api = " in ini and "password" not in ini
    assert client.get("/api/card-scanner/windows-kit").status_code == 401


# --- in vendita ovunque ----------------------------------------------------


def test_one_click_puts_the_card_on_site_and_cardtrader(client, admin_headers):
    carta = _carta_confermata(client, admin_headers)
    r = client.post(f"/api/card-scanner/cards/{carta['id']}/publish",
                    json={"site": True, "cardtrader": True}, headers=admin_headers)
    assert r.status_code == 200, r.text
    assert r.json() == {"cardtrader": {"ok": True, "detail": None}, "site": {"ok": True, "detail": None}}
    c = client.get("/api/card-scanner/cards", headers=admin_headers).json()[0]
    assert c["site_status"] == "PUBLISHED" and c["cardtrader_product_id"] == 777


def test_a_channel_that_fails_does_not_stop_the_others(client, admin_headers, monkeypatch):
    from utils import ebay_client as eb
    monkeypatch.setattr(eb, "is_configured", lambda: True)
    carta = _carta_confermata(client, admin_headers)
    r = client.post(f"/api/card-scanner/cards/{carta['id']}/publish",
                    json={"site": True, "cardtrader": True, "ebay": True}, headers=admin_headers).json()
    assert r["cardtrader"]["ok"] and r["site"]["ok"]
    assert r["ebay"]["ok"] is False and "Impostazioni eBay" in r["ebay"]["detail"]


def test_republishing_does_not_duplicate_listings(client, admin_headers, mondo_finto):
    carta = _carta_confermata(client, admin_headers)
    corpo = {"site": True, "cardtrader": True}
    a = client.post(f"/api/card-scanner/cards/{carta['id']}/publish", json=corpo, headers=admin_headers)
    b = client.post(f"/api/card-scanner/cards/{carta['id']}/publish", json=corpo, headers=admin_headers)
    assert a.status_code == b.status_code == 200
    assert len(mondo_finto) == 1  # una sola inserzione CardTrader creata
    assert b.json()["cardtrader"]["ok"]  # la seconda volta la si aggiorna


def test_ebay_listing_has_a_link(client, admin_headers, db_session, monkeypatch):
    from utils import ebay_client as eb
    monkeypatch.setattr(eb, "is_sandbox", lambda: False)
    carta = _carta_confermata(client, admin_headers)
    card = db_session.get(PersonalCard, carta["id"])
    card.ebay_listing_id = "135792468"
    db_session.commit()
    c = client.get("/api/card-scanner/cards", headers=admin_headers).json()[0]
    assert c["ebay_url"] == "https://www.ebay.it/itm/135792468"


# --- prezzo eBay maggiorato -------------------------------------------------


def _ebay_finto(monkeypatch, client, admin_headers):
    """eBay collegato e configurato, ma finto: registra cosa gli si manda."""
    from utils import ebay_client as eb
    inviati = {}
    monkeypatch.setattr(eb, "is_configured", lambda: True)
    monkeypatch.setattr(eb, "put_inventory_item", lambda sku, body: inviati.setdefault("item", body))
    monkeypatch.setattr(eb, "get_offers", lambda sku: {"offers": []})
    monkeypatch.setattr(eb, "create_offer", lambda body: inviati.setdefault("offer", body) and {"offerId": "OF1"})
    monkeypatch.setattr(eb, "publish_offer", lambda oid: {"listingId": "LST1"})
    client.put("/api/settings/", json={"values": {
        "ebay_fulfillment_policy_id": "F", "ebay_payment_policy_id": "P",
        "ebay_return_policy_id": "R", "ebay_merchant_location_key": "L"}}, headers=admin_headers)
    return inviati


def _carta_con_foto_pubblica(client, admin_headers, db_session, prezzo="3.00"):
    """Carta pronta per eBay: `prezzo` e' sia il prezzo della carta sia il
    minimo CardTrader, da cui parte la regola del prezzo eBay."""
    carta = _carta_confermata(client, admin_headers)
    card = db_session.get(PersonalCard, carta["id"])
    card.images = ["https://api.example.test/static/scans/1/x.webp"]
    card.list_price = prezzo
    card.cardtrader_price = prezzo
    db_session.commit()
    return carta


def test_ebay_price_gets_the_ebay_markup(client, admin_headers, db_session, monkeypatch):
    from models.db import MarketplaceFee
    db_session.add(MarketplaceFee(marketplace="ebay", category_id=None, markup_percent=13, fixed_fee=0))
    db_session.commit()
    inviati = _ebay_finto(monkeypatch, client, admin_headers)
    carta = _carta_con_foto_pubblica(client, admin_headers, db_session)
    r = client.post(f"/api/card-scanner/cards/{carta['id']}/ebay", headers=admin_headers)
    assert r.status_code == 200, r.text
    # 3 / (1 - 0,13) = 3,45 (la commissione si paga sul lordo), poi la
    # regola di Vinted: +2 all'euro sopra = 6
    assert r.json()["price_eur"] == 6.0
    assert inviati["offer"]["pricingSummary"]["price"]["value"] == "6.00"


def test_ebay_markup_falls_back_like_the_article_page(client, admin_headers, db_session, monkeypatch):
    """Nessuna commissione configurata: +11%, come la scheda articolo."""
    inviati = _ebay_finto(monkeypatch, client, admin_headers)
    carta = _carta_con_foto_pubblica(client, admin_headers, db_session, prezzo="10.00")
    client.post(f"/api/card-scanner/cards/{carta['id']}/ebay", headers=admin_headers)
    assert inviati["offer"]["pricingSummary"]["price"]["value"] == "14.00"  # 10 / 0,89 = 11,24, +2 → 14


def test_ebay_price_covers_percent_and_fixed_fee(client, admin_headers, db_session, monkeypatch):
    """6,5% + 0,35 €, la commissione eBay delle carte: tolta quella, alla
    carta da 3 € restano 3 €. Sotto 1 € anche coi costi: 1 €, il minimo."""
    from models.db import MarketplaceFee
    db_session.add(MarketplaceFee(marketplace="ebay", category_id=None, markup_percent=6.5, fixed_fee=0.35))
    db_session.commit()
    inviati = _ebay_finto(monkeypatch, client, admin_headers)
    carta = _carta_con_foto_pubblica(client, admin_headers, db_session, prezzo="3.00")
    # 3,59 copre la commissione; poi la regola: +2 all'euro sopra = 6
    assert client.post(f"/api/card-scanner/cards/{carta['id']}/ebay", headers=admin_headers).json()["price_eur"] == 6.0
    lordo = 3.59
    assert round(lordo - lordo * 0.065 - 0.35, 2) >= 3.00

    economica = _carta_con_foto_pubblica(client, admin_headers, db_session, prezzo="0.13")
    r = client.post(f"/api/card-scanner/cards/{economica['id']}/ebay", headers=admin_headers)
    assert r.json()["price_eur"] == 1.00


def test_category_markup_wins_over_the_default(db_session):
    from models.db import Category, MarketplaceFee
    from utils.card_listing import marketplace_markup
    carte = Category(name="Carte", slug="carte-t")
    db_session.add(carte); db_session.flush()
    poke = Category(name="Pokemon", slug="pokemon-t", parent_id=carte.id)
    db_session.add(poke); db_session.flush()
    db_session.add_all([
        MarketplaceFee(marketplace="ebay", category_id=None, markup_percent=11, fixed_fee=0),
        MarketplaceFee(marketplace="ebay", category_id=carte.id, markup_percent=14, fixed_fee=0),
    ])
    db_session.commit()
    assert marketplace_markup(db_session, "ebay", poke.id) == 14     # dal padre
    db_session.add(MarketplaceFee(marketplace="ebay", category_id=poke.id, markup_percent=9, fixed_fee=0))
    db_session.commit()
    assert marketplace_markup(db_session, "ebay", poke.id) == 9      # la sua
    assert marketplace_markup(db_session, "cardtrader", poke.id) == 0  # niente ripiego


def _errore_25098():
    from utils import ebay_client as eb
    return eb.EbayError("eBay 400 su /publish", 400, {"errors": [{
        "errorId": 25098, "message": "Questa inserzione viola le regole (Offerte di acquisto o "
        "vendita al di fuori di eBay). Impossibile applicare l'opzione Rimetti in vendita."}]})


def test_offer_blocked_by_ebay_is_replaced_with_a_clean_one(client, admin_headers, db_session, monkeypatch):
    """eBay ha tolto l'inserzione e non lascia ripubblicare quell'offerta:
    si cancella e si riparte da uno SKU nuovo."""
    from utils import ebay_client as eb
    _ebay_finto(monkeypatch, client, admin_headers)
    carta = _carta_con_foto_pubblica(client, admin_headers, db_session)
    card = db_session.get(PersonalCard, carta["id"])
    card.ebay_sku, card.ebay_offer_id = f"NN-PC-{card.id}", "VECCHIA"
    db_session.commit()

    cancellate, pubblicate, creati = [], [], []
    monkeypatch.setattr(eb, "update_offer", lambda oid, body: None)
    monkeypatch.setattr(eb, "delete_offer", lambda oid: cancellate.append(oid))
    monkeypatch.setattr(eb, "create_offer", lambda body: creati.append(body["sku"]) or {"offerId": "NUOVA"})

    def publish(oid):
        pubblicate.append(oid)
        if oid == "VECCHIA":
            raise _errore_25098()
        return {"listingId": "LST2"}
    monkeypatch.setattr(eb, "publish_offer", publish)

    r = client.post(f"/api/card-scanner/cards/{carta['id']}/ebay", headers=admin_headers)
    assert r.status_code == 200, r.text
    assert r.json()["action"] == "recreated"
    assert cancellate == ["VECCHIA"] and pubblicate == ["VECCHIA", "NUOVA"]
    assert creati == [f"NN-PC-{card.id}-r2"]
    db_session.refresh(card)
    assert (card.ebay_sku, card.ebay_offer_id, card.ebay_listing_id) == (f"NN-PC-{card.id}-r2", "NUOVA", "LST2")


def test_blocked_again_says_what_to_fix(client, admin_headers, db_session, monkeypatch):
    from utils import ebay_client as eb
    _ebay_finto(monkeypatch, client, admin_headers)
    carta = _carta_con_foto_pubblica(client, admin_headers, db_session)
    monkeypatch.setattr(eb, "delete_offer", lambda oid: None)
    def sempre_bloccata(oid):
        raise _errore_25098()
    monkeypatch.setattr(eb, "publish_offer", sempre_bloccata)
    r = client.post(f"/api/card-scanner/cards/{carta['id']}/ebay", headers=admin_headers)
    assert r.status_code == 400
    assert "footer eBay" in r.json()["detail"]


def test_discarded_scan_leaves_the_queue(client, admin_headers):
    scan = _carica(client, admin_headers).json()
    r = client.delete(f"/api/card-scanner/scans/{scan['id']}", headers=admin_headers)
    assert r.status_code == 204
    assert client.get("/api/card-scanner/scans", headers=admin_headers).json() == []


def test_only_admins(client):
    assert client.get("/api/card-scanner/status").status_code == 401


# --- eBay: inserzione con varianti -----------------------------------------


@pytest.fixture
def ebay_finto(client, admin_headers, monkeypatch):
    """eBay collegato e configurato, che registra cosa gli si chiede."""
    from utils import card_listing as cl, ebay_client as eb
    chiamate = {"items": {}, "offers": [], "groups": {}, "published": [], "withdrawn": [], "deleted": []}
    monkeypatch.setattr(eb, "is_configured", lambda: True)
    monkeypatch.setattr(cl, "_immagini", lambda card: [f"https://nerdnostalgia.store/static/scans/{card.id}.webp"])
    monkeypatch.setattr(eb, "put_inventory_item", lambda sku, body: chiamate["items"].__setitem__(sku, body))
    monkeypatch.setattr(eb, "get_offers", lambda sku: {"offers": []})

    def crea_offerta(body):
        chiamate["offers"].append(body)
        return {"offerId": f"O{len(chiamate['offers'])}"}
    monkeypatch.setattr(eb, "create_offer", crea_offerta)
    monkeypatch.setattr(eb, "update_offer", lambda oid, body: None)
    monkeypatch.setattr(eb, "put_inventory_item_group", lambda k, body: chiamate["groups"].__setitem__(k, body))
    monkeypatch.setattr(eb, "get_inventory_item_group", lambda k: chiamate["groups"][k])
    monkeypatch.setattr(eb, "publish_by_inventory_item_group",
                        lambda k: chiamate["published"].append(k) or {"listingId": "800000000001"})
    monkeypatch.setattr(eb, "withdraw_by_inventory_item_group", lambda k: chiamate["withdrawn"].append(k))
    monkeypatch.setattr(eb, "delete_offer", lambda oid: chiamate["deleted"].append(oid))
    monkeypatch.setattr(eb, "publish_offer", lambda oid: {"listingId": "800000000099"})
    chiamate["groups_deleted"] = []
    monkeypatch.setattr(eb, "delete_inventory_item_group", lambda k: chiamate["groups_deleted"].append(k))
    client.put("/api/settings/", json={"values": {
        "ebay_fulfillment_policy_id": "F1", "ebay_payment_policy_id": "P1",
        "ebay_return_policy_id": "R1", "ebay_merchant_location_key": "casa",
    }}, headers=admin_headers)
    return chiamate


def test_cards_go_on_ebay_as_one_listing_with_variations(client, admin_headers, db_session, ebay_finto):
    a = _carta_confermata(client, admin_headers)
    b = _carta_confermata(client, admin_headers)
    r = client.post("/api/card-scanner/ebay-group", headers=admin_headers,
                    json={"card_ids": [a["id"], b["id"]], "title": "Carte Pokemon singole"})
    assert r.status_code == 200, r.text
    esito = r.json()
    assert esito["count"] == 2 and esito["listing_id"] == "800000000001"
    assert esito["url"].endswith("/itm/800000000001")

    gruppo = ebay_finto["groups"][esito["group_key"]]
    assert gruppo["title"] == "Carte Pokemon singole"
    assert gruppo["variantSKUs"] == [f"NN-PC-{a['id']}", f"NN-PC-{b['id']}"]
    voci = gruppo["variesBy"]["specifications"][0]["values"]
    # Stessa carta due volte: la seconda voce si distingue, eBay le vuole diverse
    assert voci[0] == "Durant ex 004/191 Excellent"
    assert voci[1] == f"Durant ex 004/191 Excellent #{b['id']}"
    assert ebay_finto["items"][f"NN-PC-{b['id']}"]["product"]["aspects"]["Carta"] == [voci[1]]
    # Le offerte si creano ma si pubblica solo il gruppo
    assert len(ebay_finto["offers"]) == 2 and ebay_finto["published"] == [esito["group_key"]]

    for carta in (a, b):
        card = db_session.get(PersonalCard, carta["id"])
        db_session.refresh(card)
        assert card.ebay_group_key == esito["group_key"]
        assert card.ebay_listing_id == "800000000001"


def test_deleting_a_card_takes_it_out_of_the_group_without_rewriting_the_others(
        client, admin_headers, db_session, ebay_finto, monkeypatch):
    """Con decine di voci riscriverle tutte falliva al primo 500 di eBay:
    si aggiorna solo l'elenco delle varianti."""
    from utils import ebay_client as eb
    cancellati = []
    monkeypatch.setattr(eb, "delete_inventory_item", lambda sku: cancellati.append(sku))
    a, b, c = (_carta_confermata(client, admin_headers) for _ in range(3))
    chiave = client.post("/api/card-scanner/ebay-group", headers=admin_headers,
                         json={"card_ids": [a["id"], b["id"], c["id"]], "title": "Carte"}).json()["group_key"]
    ebay_finto["items"].clear()

    r = client.delete(f"/api/card-scanner/cards/{a['id']}", headers=admin_headers)
    assert r.status_code == 204, r.text
    gruppo = ebay_finto["groups"][chiave]
    assert gruppo["variantSKUs"] == [f"NN-PC-{b['id']}", f"NN-PC-{c['id']}"]
    voci = gruppo["variesBy"]["specifications"][0]["values"]
    assert voci == ["Durant ex 004/191 Excellent", f"Durant ex 004/191 Excellent #{c['id']}"]
    # Solo b cambia voce (perde il "#id": ora e' la prima): solo b si riscrive
    assert list(ebay_finto["items"]) == [f"NN-PC-{b['id']}"]
    assert cancellati == [f"NN-PC-{a['id']}"]
    for carta in (b, c):
        card = db_session.get(PersonalCard, carta["id"])
        db_session.refresh(card)
        assert card.ebay_group_key == chiave and card.ebay_listing_id == "800000000001"


def test_variations_need_two_free_cards(client, admin_headers, ebay_finto):
    a = _carta_confermata(client, admin_headers)
    r = client.post("/api/card-scanner/ebay-group", headers=admin_headers,
                    json={"card_ids": [a["id"]], "title": "Carte"})
    assert r.status_code == 400 and "almeno 2" in r.json()["detail"]

    b = _carta_confermata(client, admin_headers)
    assert client.post(f"/api/card-scanner/cards/{b['id']}/ebay", headers=admin_headers).status_code == 200  # da sola
    r = client.post("/api/card-scanner/ebay-group", headers=admin_headers,
                    json={"card_ids": [a["id"], b["id"]], "title": "Carte"})
    assert r.status_code == 400 and "da sola" in r.json()["detail"]


def test_card_sold_elsewhere_leaves_the_listing_others_stay(client, admin_headers, db_session, ebay_finto):
    carte = [_carta_confermata(client, admin_headers) for _ in range(3)]
    chiave = client.post("/api/card-scanner/ebay-group", headers=admin_headers,
                         json={"card_ids": [c["id"] for c in carte], "title": "Carte"}).json()["group_key"]

    r = client.delete(f"/api/card-scanner/cards/{carte[0]['id']}/ebay", headers=admin_headers)
    assert r.status_code < 300, r.text
    assert ebay_finto["groups"][chiave]["variantSKUs"] == [f"NN-PC-{c['id']}" for c in carte[1:]]
    assert ebay_finto["withdrawn"] == []

    # Ne resterebbe una sola: l'inserzione con varianti si chiude
    client.delete(f"/api/card-scanner/cards/{carte[1]['id']}/ebay", headers=admin_headers)
    assert ebay_finto["withdrawn"] == [chiave]
    ultima = db_session.get(PersonalCard, carte[2]["id"])
    db_session.refresh(ultima)
    assert ultima.ebay_group_key is None and ultima.ebay_listing_id is None


def test_cards_can_join_an_existing_listing(client, admin_headers, ebay_finto):
    a, b, c = (_carta_confermata(client, admin_headers) for _ in range(3))
    chiave = client.post("/api/card-scanner/ebay-group", headers=admin_headers,
                         json={"card_ids": [a["id"], b["id"]], "title": "Carte Pokemon"}).json()["group_key"]
    r = client.post("/api/card-scanner/ebay-group", headers=admin_headers,
                    json={"card_ids": [c["id"]], "group_key": chiave})
    assert r.status_code == 200, r.text
    assert r.json()["count"] == 3
    assert ebay_finto["groups"][chiave]["title"] == "Carte Pokemon"
    gruppi = client.get("/api/card-scanner/ebay-groups", headers=admin_headers).json()
    assert len(gruppi) == 1
    g = gruppi[0]
    # Quanto serve per riconoscerla nel menu
    assert (g["group_key"], g["listing_id"], g["count"], g["sold"]) == (chiave, "800000000001", 3, 0)
    assert g["title"] == "Carte Pokemon" and g["sets"] == ["Surging Sparks"]
    assert g["url"].endswith("/itm/800000000001") and g["updated_at"]


def test_refused_variations_leave_the_cards_free(client, admin_headers, db_session, ebay_finto, monkeypatch):
    """eBay rifiuta la pubblicazione: le carte non devono restare agganciate
    a un gruppo che non esiste, se no non si vendono piu' nemmeno da sole."""
    from utils import ebay_client as eb

    def rifiuta(k):
        raise eb.EbayError("eBay 400", 400, {"errors": [{"errorId": 25001, "message": "no"}]})
    monkeypatch.setattr(eb, "publish_by_inventory_item_group", rifiuta)
    a, b = (_carta_confermata(client, admin_headers) for _ in range(2))
    r = client.post("/api/card-scanner/ebay-group", headers=admin_headers,
                    json={"card_ids": [a["id"], b["id"]], "title": "Carte"})
    assert r.status_code == 502 and "25001" in r.json()["detail"]
    assert len(ebay_finto["groups_deleted"]) == 1
    for carta in (a, b):
        card = db_session.get(PersonalCard, carta["id"])
        db_session.refresh(card)
        assert card.ebay_group_key is None
    # E da sola si pubblica
    r = client.post(f"/api/card-scanner/cards/{a['id']}/ebay", headers=admin_headers)
    assert r.status_code == 200, r.text


def test_card_stuck_in_a_never_published_group_is_free_again(client, admin_headers, db_session, ebay_finto):
    """Il caso di produzione: carte rimaste con ebay_group_key ma senza
    inserzione, da prima del fix."""
    a = _carta_confermata(client, admin_headers)
    card = db_session.get(PersonalCard, a["id"])
    card.ebay_group_key = "NN-GRP-vecchio"
    db_session.commit()
    r = client.post(f"/api/card-scanner/cards/{a['id']}/ebay", headers=admin_headers)
    assert r.status_code == 200, r.text
    assert ebay_finto["groups_deleted"] == ["NN-GRP-vecchio"]


def test_ebay_price_is_never_under_one_euro_the_other_channels_keep_theirs(
        client, admin_headers, db_session, ebay_finto):
    """eBay non accetta prezzi fissi sotto 1 €: su eBay la carta va a 1 €,
    sul sito resta al suo prezzo."""
    from models.db import Article
    a, b = (_carta_confermata(client, admin_headers) for _ in range(2))
    client.patch(f"/api/personal-cards/{a['id']}", json={"list_price": "0.12"}, headers=admin_headers)
    card = db_session.get(PersonalCard, a["id"])
    card.cardtrader_price = 0.10
    db_session.commit()

    r = client.post("/api/card-scanner/ebay-group", headers=admin_headers,
                    json={"card_ids": [a["id"], b["id"]], "title": "Carte"})
    assert r.status_code == 200, r.text
    prezzi = [o["pricingSummary"]["price"]["value"] for o in ebay_finto["offers"]]
    assert prezzi[0] == "1.00"

    art_id = client.post(f"/api/card-scanner/cards/{a['id']}/site", headers=admin_headers).json()["article_id"]
    assert float(db_session.get(Article, art_id).price) == 0.20   # sul sito minimo 0,20


def test_each_platform_can_have_its_own_price(client, admin_headers, db_session, monkeypatch, mondo_finto):
    """Tre prezzi: il sito usa quello della carta, CardTrader ed eBay il
    loro se scritto, se no il calcolato (eBay: commissioni, minimo 1 €)."""
    from models.db import Article
    inviati = _ebay_finto(monkeypatch, client, admin_headers)
    carta = _carta_con_foto_pubblica(client, admin_headers, db_session, prezzo="3.00")

    card = client.get("/api/card-scanner/cards", headers=admin_headers).json()[0]
    assert card["cardtrader_price_auto"] == 3.0
    assert card["ebay_price_auto"] == 6.0  # 3 / 0,89 = 3,38 (ripiego 11% senza commissioni), +2 → 6

    r = client.patch(f"/api/personal-cards/{carta['id']}", headers=admin_headers,
                     json={"list_price_cardtrader": "2.50", "list_price_ebay": "4.20"})
    assert r.status_code == 200, r.text
    client.post(f"/api/card-scanner/cards/{carta['id']}/cardtrader", headers=admin_headers)
    assert mondo_finto[-1]["price_eur"] == 2.50
    # Scritto a mano 4,20: resta 4,20 (i centesimi non si arrotondano)
    assert client.post(f"/api/card-scanner/cards/{carta['id']}/ebay", headers=admin_headers).json()["price_eur"] == 4.2
    # Il sito resta al prezzo della carta (4,40 €), qualunque cosa si scriva per gli altri
    sito = _carta_confermata(client, admin_headers)
    client.patch(f"/api/personal-cards/{sito['id']}", headers=admin_headers,
                 json={"list_price_cardtrader": "2.50", "list_price_ebay": "4.20"})
    r = client.post(f"/api/card-scanner/cards/{sito['id']}/site", headers=admin_headers)
    assert r.status_code == 200, r.text
    assert float(db_session.get(Article, r.json()["article_id"]).price) == 4.40

    # Anche scritto a mano, su eBay mai sotto 1 €
    from utils import ebay_client as eb
    aggiornate = []
    monkeypatch.setattr(eb, "update_offer", lambda oid, body: aggiornate.append(body))
    client.patch(f"/api/personal-cards/{carta['id']}", headers=admin_headers, json={"list_price_ebay": "0.50"})
    r = client.post(f"/api/card-scanner/cards/{carta['id']}/ebay", headers=admin_headers)
    assert r.status_code == 200, r.text
    assert r.json()["price_eur"] == 1.00
    assert aggiornate[-1]["pricingSummary"]["price"]["value"] == "1.00"


def test_site_page_links_to_the_same_card_on_cardtrader_and_ebay(client, admin_headers, db_session, monkeypatch):
    """La pagina dell'articolo sa dove la stessa carta e' in vendita anche
    fuori dal sito; l'elenco no (costerebbe una query per articolo)."""
    carta = _carta_confermata(client, admin_headers)
    art_id = client.post(f"/api/card-scanner/cards/{carta['id']}/site", headers=admin_headers).json()["article_id"]
    assert client.get(f"/api/articles/{art_id}").json()["marketplace_links"] == {}

    client.post(f"/api/card-scanner/cards/{carta['id']}/cardtrader", headers=admin_headers)
    card = db_session.get(PersonalCard, carta["id"])
    card.ebay_listing_id = "800000000123"
    db_session.commit()
    links = client.get(f"/api/articles/{art_id}").json()["marketplace_links"]
    assert links["cardtrader"] == "https://www.cardtrader.com/cards/10"
    assert links["ebay"].endswith("/itm/800000000123")

    from models.db import Article
    from models.db.articles import VintedStatus
    art = db_session.get(Article, art_id)
    art.vinted_url, art.vinted_status = "https://www.vinted.it/items/42-goldeen", VintedStatus.LISTED
    db_session.commit()
    links = client.get(f"/api/articles/{art_id}").json()["marketplace_links"]
    assert links["vinted"] == "https://www.vinted.it/items/42-goldeen"
    assert links["ebay"].endswith("/itm/800000000123")
    assert all(a["marketplace_links"] == {} for a in client.get("/api/articles/").json()["items"])


def test_italian_card_uses_the_italian_names_in_titles(client, admin_headers, db_session, monkeypatch):
    """Carta italiana: titoli col nome stampato ("Scintille Folgoranti"),
    non quello inglese di CardTrader. Una spagnola resta in inglese."""
    from models.db import Article
    from utils import card_listing as cl, card_names_it as cn
    monkeypatch.setattr(cn, "cerca", lambda *a, **kw: ("Durant-ex", "Scintille Folgoranti"))
    carta = _carta_confermata(client, admin_headers)
    card = db_session.get(PersonalCard, carta["id"])
    db_session.refresh(card)
    assert (card.name_it, card.collection_it) == ("Durant-ex", "Scintille Folgoranti")

    art_id = client.post(f"/api/card-scanner/cards/{carta['id']}/site", headers=admin_headers).json()["article_id"]
    assert "Durant-ex · Scintille Folgoranti 004/191" in db_session.get(Article, art_id).title
    assert "Durant-ex 004/191" in cl.ebay_title(card) and "Scintille Folgoranti" in cl.ebay_title(card)

    card.language = "es"
    assert "Durant ex" in cl.ebay_title(card) and "Surging Sparks" in cl.site_title(card)


def test_article_page_gives_the_vinted_title_of_the_card(client, admin_headers, db_session):
    carta = _carta_confermata(client, admin_headers)
    art_id = client.post(f"/api/card-scanner/cards/{carta['id']}/site", headers=admin_headers).json()["article_id"]
    a = client.get(f"/api/articles/{art_id}").json()
    assert a["vinted_title"] == "Durant ex 4 surging sparks IT pokemon"
    assert a["vinted_description"].splitlines()[1] == "Lingua: Italiano"


def test_existing_cards_get_italian_names_and_site_titles(client, admin_headers, db_session, monkeypatch):
    """Carte confermate prima dei nomi italiani: le sistema il job, e
    l'articolo del sito cambia titolo senza ripubblicarlo."""
    from models.db import Article
    from utils import card_listing as cl, card_names_it as cn
    carta = _carta_confermata(client, admin_headers)          # nomi finti: nessuno
    art_id = client.post(f"/api/card-scanner/cards/{carta['id']}/site", headers=admin_headers).json()["article_id"]
    assert "Surging Sparks" in db_session.get(Article, art_id).title

    monkeypatch.setattr(cn, "cerca", lambda *a, **kw: ("Durant-ex", "Scintille Folgoranti"))
    esito = cl.aggiorna_nomi_italiani(db_session, pausa=0)
    assert (esito["trovate"], esito["articoli"]) == (1, 1)
    db_session.expire_all()
    titolo = db_session.get(Article, art_id).title
    assert "Durant-ex · Scintille Folgoranti" in titolo
    # Seconda passata: niente da rifare
    assert cl.aggiorna_nomi_italiani(db_session, pausa=0)["carte"] == 0


def test_selling_price_follows_the_suggestion_until_changed_by_hand(client, admin_headers, db_session, monkeypatch):
    """Rivalutando, un prezzo mai toccato segue il nuovo suggerito (le carte
    valutate col vecchio calcolo si sistemano); uno scritto a mano resta."""
    from utils import cardtrader_client as ct
    carta = _carta_confermata(client, admin_headers)                   # 4,40
    monkeypatch.setattr(ct, "suggested_price_cents", lambda bp, pos, **kw: {
        "cents": 260, "position": 1, "total": 9, "all_cents": [], "filtered": True})
    r = client.post(f"/api/card-scanner/cards/{carta['id']}/price", headers=admin_headers).json()
    assert float(r["card"]["list_price"]) == 2.90                      # seguito

    client.patch(f"/api/personal-cards/{carta['id']}", json={"list_price": "3.50"}, headers=admin_headers)
    monkeypatch.setattr(ct, "suggested_price_cents", lambda bp, pos, **kw: {
        "cents": 500, "position": 1, "total": 9, "all_cents": [], "filtered": True})
    r = client.post(f"/api/card-scanner/cards/{carta['id']}/price", headers=admin_headers).json()
    assert float(r["card"]["estimated_value"]) == 5.50
    assert float(r["card"]["list_price"]) == 3.50                      # scritto a mano: resta


# --- correzione dalla collezione ----------------------------------------


def _altro_blueprint(db_session):
    db_session.add(CardBlueprint(
        id=11, game_id=5, expansion_id=1, expansion_code="ssp", expansion_name="Surging Sparks",
        name="Pikachu ex", collector_number="057", number_norm="57", dhash="0" * 64,
        editable="first_edition,pokemon_language:en|it,pokemon_reverse",
    ))
    db_session.commit()


def test_wrong_card_is_corrected_and_its_listings_follow(client, admin_headers, db_session, mondo_finto, monkeypatch):
    from models.db import Article
    from utils import cardtrader_client as ct
    ritirate = []
    monkeypatch.setattr(ct, "delete_product", lambda pid: ritirate.append(pid))
    _altro_blueprint(db_session)
    carta = _carta_confermata(client, admin_headers)
    client.post(f"/api/card-scanner/cards/{carta['id']}/cardtrader", headers=admin_headers)
    art_id = client.post(f"/api/card-scanner/cards/{carta['id']}/site", headers=admin_headers).json()["article_id"]

    r = client.patch(f"/api/card-scanner/cards/{carta['id']}", headers=admin_headers,
                     json={"blueprint_id": 11, "condition": "Poor"})
    assert r.status_code == 200, r.text
    esito = r.json()
    assert esito["warnings"] == {}
    assert esito["card"]["name"] == "Pikachu ex" and esito["card"]["printed_code"] == "057"
    assert esito["card"]["condition"] == "Poor"
    # CardTrader non si modifica: la vecchia inserzione via, una nuova giusta
    assert ritirate == [777]
    assert mondo_finto[-1]["blueprint_id"] == 11 and mondo_finto[-1]["condition"] == "Poor"
    art = db_session.get(Article, art_id)
    db_session.refresh(art)
    assert "Pikachu ex" in art.title and "PO" in art.title


def test_only_quantity_changes_the_cardtrader_listing_in_place(client, admin_headers, mondo_finto, monkeypatch):
    from utils import cardtrader_client as ct
    ritirate, aggiornati = [], []
    monkeypatch.setattr(ct, "delete_product", lambda pid: ritirate.append(pid))
    monkeypatch.setattr(ct, "update_product", lambda pid, **kw: aggiornati.append((pid, kw)))
    carta = _carta_confermata(client, admin_headers)
    client.post(f"/api/card-scanner/cards/{carta['id']}/cardtrader", headers=admin_headers)

    r = client.patch(f"/api/card-scanner/cards/{carta['id']}", headers=admin_headers, json={"quantity": 3})
    assert r.status_code == 200, r.text
    assert ritirate == [] and aggiornati and aggiornati[-1][1]["quantity"] == 3


def test_correcting_a_card_in_a_variations_listing_rewrites_only_its_entry(
        client, admin_headers, db_session, ebay_finto):
    a, b, c = (_carta_confermata(client, admin_headers) for _ in range(3))
    chiave = client.post("/api/card-scanner/ebay-group", headers=admin_headers,
                         json={"card_ids": [a["id"], b["id"], c["id"]], "title": "Carte"}).json()["group_key"]
    ebay_finto["items"].clear()

    r = client.patch(f"/api/card-scanner/cards/{b['id']}", headers=admin_headers, json={"condition": "Poor"})
    assert r.status_code == 200, r.text
    assert r.json()["warnings"] == {}
    voci = ebay_finto["groups"][chiave]["variesBy"]["specifications"][0]["values"]
    assert voci[1] == "Durant ex 004/191 Poor"
    assert list(ebay_finto["items"]) == [f"NN-PC-{b['id']}"]
    assert ebay_finto["published"][-1] == chiave


def test_sold_card_is_not_corrected(client, admin_headers, db_session):
    carta = _carta_confermata(client, admin_headers)
    card = db_session.get(PersonalCard, carta["id"])
    card.status = "SOLD"
    db_session.commit()
    r = client.patch(f"/api/card-scanner/cards/{carta['id']}", headers=admin_headers, json={"condition": "Poor"})
    assert r.status_code == 400


def test_new_price_in_the_collection_reaches_the_listings(client, admin_headers, db_session, mondo_finto, monkeypatch):
    from models.db import Article
    from utils import cardtrader_client as ct
    aggiornati = []
    monkeypatch.setattr(ct, "update_product", lambda pid, **kw: aggiornati.append((pid, kw)))
    carta = _carta_confermata(client, admin_headers)
    client.post(f"/api/card-scanner/cards/{carta['id']}/cardtrader", headers=admin_headers)
    art_id = client.post(f"/api/card-scanner/cards/{carta['id']}/site", headers=admin_headers).json()["article_id"]

    r = client.patch(f"/api/personal-cards/{carta['id']}", headers=admin_headers,
                     json={"list_price": "9.00", "list_price_cardtrader": "8.50"})
    assert r.status_code == 200, r.text
    assert aggiornati[-1] == (777, {"price": 8.5, "quantity": 1})
    assert float(db_session.get(Article, art_id).price) == 9.0



# --- nome del file: condizione, prima edizione, copie, doppioni ----------


def test_filename_condition_and_first_edition_reach_the_card(client, admin_headers, db_session):
    scan = _carica(client, admin_headers, "4_1ed_PL.jpg").json()
    assert scan["ocr"]["condition_forced"] == "Played"
    carta = client.post(f"/api/card-scanner/scans/{scan['id']}/confirm",
                        json={"blueprint_id": 10}, headers=admin_headers).json()
    assert carta["condition"] == "Played" and carta["first_edition"] is True


def test_next_copy_raises_the_quantity_instead_of_a_new_card(client, admin_headers, db_session):
    """93_PL_001 crea la carta, 93_PL_002 e' una seconda copia: quantita' 2."""
    prima = client.post(f"/api/card-scanner/scans/{_carica(client, admin_headers, '4_PL_001.jpg').json()['id']}/confirm",
                        json={"blueprint_id": 10}, headers=admin_headers).json()
    seconda = client.post(f"/api/card-scanner/scans/{_carica(client, admin_headers, '4_PL_002.jpg').json()['id']}/confirm",
                          json={"blueprint_id": 10}, headers=admin_headers).json()
    assert seconda["id"] == prima["id"] and seconda["quantity"] == 2
    assert len(client.get("/api/card-scanner/cards", headers=admin_headers).json()) == 1


def test_same_card_scanned_again_without_copy_number_stays_a_new_card(client, admin_headers):
    """Senza contatore nel nome non si indovina: potrebbe essere uno scan
    rifatto per sbaglio, e una copia inventata in magazzino costa di piu'."""
    a = _carta_confermata(client, admin_headers)
    b = _carta_confermata(client, admin_headers)
    assert a["id"] != b["id"] and b["quantity"] == 1


def test_same_file_uploaded_again_is_discarded_as_duplicate(client, admin_headers):
    primo = _carica(client, admin_headers, "48_NM.jpg").json()
    di_nuovo = _carica(client, admin_headers, "48_NM.jpg").json()
    assert primo["status"] == "PENDING"
    assert di_nuovo["status"] == "DISCARDED" and f"#{primo['id']}" in di_nuovo["error"]
    # Un'altra copia ha un altro nome: non e' un doppione
    assert _carica(client, admin_headers, "48_NM_002.jpg").json()["status"] == "PENDING"


def test_article_page_says_it_costs_less_here(client, admin_headers, db_session):
    """La carta costa 4,40 sul sito: eBay (commissioni) e Vinted (regola
    +2 €) costano di piu', e la pagina lo sa."""
    carta = _carta_confermata(client, admin_headers)
    art_id = client.post(f"/api/card-scanner/cards/{carta['id']}/site", headers=admin_headers).json()["article_id"]
    # Finche' non e' in vendita altrove non c'e' niente da confrontare
    assert client.get(f"/api/articles/{art_id}").json()["prices_elsewhere"] == {}

    from models.db import Article, PersonalCard
    from models.db.articles import VintedStatus
    db_session.get(PersonalCard, carta["id"]).ebay_listing_id = "777"
    db_session.get(PersonalCard, carta["id"]).cardtrader_product_id = 555
    db_session.get(Article, art_id).vinted_status = VintedStatus.LISTED
    db_session.commit()
    altrove = client.get(f"/api/articles/{art_id}").json()["prices_elsewhere"]
    assert altrove["ebay"] > 4.40 and altrove["vinted"] >= 6.0
    assert "cardtrader" not in altrove   # stesso prezzo del sito: niente da dire


def _articolo_carta(db_session, **kw):
    from models.db import Article, ArticleStatus, User
    admin = db_session.query(User).first()
    dati = dict(user_id=admin.id, title="Pokémon · Vaporeon · Jungle 12/64 (IT, SP)", price=12,
                status=ArticleStatus.PUBLISHED, card_collection="Jungle", card_number="12/64",
                card_condition="Slightly Played", card_language="it",
                images=["https://api.example.test/static/articles/1/a.webp"])
    art = Article(**{**dati, **kw})
    db_session.add(art)
    db_session.commit()
    return art


def test_site_article_joins_an_existing_listing_with_variations(client, admin_headers, db_session, ebay_finto):
    """Un articolo-carta fatto a mano entra nelle varianti: diventa una
    carta della collezione, e da li' vale tutto quello delle carte."""
    a, b = (_carta_confermata(client, admin_headers) for _ in range(2))
    chiave = client.post("/api/card-scanner/ebay-group", headers=admin_headers,
                         json={"card_ids": [a["id"], b["id"]], "title": "Carte Pokemon"}).json()["group_key"]
    art = _articolo_carta(db_session)
    r = client.post(f"/api/articles/{art.id}/ebay/group", headers=admin_headers, json={"group_key": chiave})
    assert r.status_code == 200, r.text
    assert r.json()["count"] == 3

    carta = db_session.query(PersonalCard).filter(PersonalCard.article_id == art.id).one()
    assert carta.name == "Vaporeon" and carta.game_id == 5 and carta.ebay_group_key == chiave
    voci = ebay_finto["groups"][chiave]["variesBy"]["specifications"][0]["values"]
    assert "Vaporeon 12/64 Excellent" in voci
    # La scheda ora lo mostra come carta della collezione in vendita su eBay
    anteprima = client.get(f"/api/articles/{art.id}/ebay/preview", headers=admin_headers).json()
    assert anteprima["collection_card"] and anteprima["collection_ebay_variations"]


def test_article_already_on_ebay_alone_does_not_join_a_group(client, admin_headers, db_session, ebay_finto):
    a, b = (_carta_confermata(client, admin_headers) for _ in range(2))
    chiave = client.post("/api/card-scanner/ebay-group", headers=admin_headers,
                         json={"card_ids": [a["id"], b["id"]], "title": "Carte Pokemon"}).json()["group_key"]
    art = _articolo_carta(db_session, ebay_listing_id="226500000001")
    r = client.post(f"/api/articles/{art.id}/ebay/group", headers=admin_headers, json={"group_key": chiave})
    assert r.status_code == 400 and "da solo" in r.json()["detail"]
    assert db_session.query(PersonalCard).filter(PersonalCard.article_id == art.id).count() == 0


def test_group_that_does_not_exist_leaves_the_article_as_it_was(client, admin_headers, db_session, ebay_finto):
    art = _articolo_carta(db_session)
    r = client.post(f"/api/articles/{art.id}/ebay/group", headers=admin_headers, json={"group_key": "NN-GRP-boh"})
    assert r.status_code == 400
    assert db_session.query(PersonalCard).filter(PersonalCard.article_id == art.id).count() == 0


def test_scan_is_saved_on_the_mat_and_retroactive_is_idempotent(client, admin_headers):
    from utils import card_sfondo, storage
    scan = _carica(client, admin_headers).json()
    path = storage.path_from_internal_url(scan["image_url"])
    with Image.open(path) as im:
        assert max(im.getpixel((3, 3))[:3]) < 140                    # tappetino attorno alla carta
        assert max(im.getpixel((im.width // 2, im.height // 2))[:3]) > 200
        composta = im.size
    nuda = card_sfondo.leggi_carta(path).size                        # la carta nuda, per l'analisi
    assert nuda[0] < composta[0] and nuda[1] < composta[1]
    r = client.post("/api/card-scanner/sfondo-nero", headers=admin_headers)
    assert r.status_code == 200, r.text
    assert r.json()["errori"] == 0
    # Quelli gia' sul tappetino non si toccano
    assert client.post("/api/card-scanner/sfondo-nero", headers=admin_headers).json()["scan"] == 0
    assert client.post("/api/card-scanner/sfondo-nero").status_code == 401


def test_cards_from_before_get_the_cover_once(client, admin_headers, db_session):
    """Carte caricate prima della copertina: la si aggiunge, una volta sola."""
    from utils import card_sfondo, storage
    carta = _carta_confermata(client, admin_headers)
    card = db_session.get(PersonalCard, carta["id"])
    db_session.refresh(card)
    card.images = card.images[1:]                     # com'erano prima
    db_session.commit()
    r = client.post("/api/card-scanner/copertine", headers=admin_headers)
    assert r.status_code == 200, r.text
    assert r.json()["carte"] >= 1 and r.json()["errori"] == 0
    db_session.refresh(card)
    assert card_sfondo.e_copertina(storage.path_from_internal_url(card.images[0]))
    assert len(card.images) == len(carta["images"])
    assert client.post("/api/card-scanner/copertine", headers=admin_headers).json()["carte"] == 0
    assert client.post("/api/card-scanner/copertine").status_code == 401


def test_marketplace_refusal_stays_written_on_the_card(client, admin_headers, db_session, monkeypatch):
    """CardTrader che rifiuta: il motivo resta sulla carta e nella scheda
    dell'articolo, finche' una pubblicazione non riesce."""
    from utils import cardtrader_client as ct_mod
    carta = _carta_confermata(client, admin_headers)
    art_id = client.post(f"/api/card-scanner/cards/{carta['id']}/site", headers=admin_headers).json()["article_id"]

    def rifiuta(**kw):
        raise ct_mod.CardTraderError("properties non valide", 422)
    monkeypatch.setattr(ct_mod, "create_product", rifiuta)
    r = client.post(f"/api/card-scanner/cards/{carta['id']}/publish", headers=admin_headers,
                    json={"cardtrader": True})
    assert r.json()["cardtrader"]["ok"] is False
    card = db_session.get(PersonalCard, carta["id"])
    db_session.refresh(card)
    assert "properties non valide" in card.cardtrader_error
    assert "properties non valide" in client.get(f"/api/articles/{art_id}").json()["collection_cardtrader_error"]

    monkeypatch.setattr(ct_mod, "create_product", lambda **kw: {"resource": {"id": 9}})
    assert client.post(f"/api/card-scanner/cards/{carta['id']}/cardtrader", headers=admin_headers).status_code == 200
    db_session.refresh(card)
    assert card.cardtrader_error is None and card.cardtrader_product_id == 9


def test_selected_articles_join_a_listing_with_variations_together(client, admin_headers, db_session, ebay_finto):
    a, b = (_carta_confermata(client, admin_headers) for _ in range(2))
    chiave = client.post("/api/card-scanner/ebay-group", headers=admin_headers,
                         json={"card_ids": [a["id"], b["id"]], "title": "Carte Pokemon"}).json()["group_key"]
    uno, due = _articolo_carta(db_session), _articolo_carta(db_session, title="Pokémon · Jolteon · Jungle 4/64 (IT, NM)",
                                                               card_number="4/64", card_condition="Near Mint")
    gia_su_ebay = _articolo_carta(db_session, ebay_listing_id="226500000009")
    pubblicazioni = len(ebay_finto["published"])
    r = client.post("/api/articles/ebay-group-bulk", headers=admin_headers,
                    json={"ids": [uno.id, due.id, gia_su_ebay.id], "group_key": chiave})
    assert r.status_code == 200, r.text
    assert r.json()["count"] == 4 and r.json()["added"] == 2
    assert [s["article_id"] for s in r.json()["saltati"]] == [gia_su_ebay.id]
    assert len(ebay_finto["published"]) == pubblicazioni + 1      # ripubblicata una volta sola


def test_article_of_a_scanned_card_knows_its_card_and_ebay_price(client, admin_headers, ebay_finto):
    """La scheda dell'articolo mette la carta su eBay come la Collezione."""
    carta = _carta_confermata(client, admin_headers)
    art_id = client.post(f"/api/card-scanner/cards/{carta['id']}/site", headers=admin_headers).json()["article_id"]
    info = client.get(f"/api/articles/{art_id}/ebay/preview", headers=admin_headers).json()
    assert info["collection_card"] and info["collection_card_id"] == carta["id"]
    assert info["collection_ebay_price"] and info["collection_ebay_price"] >= 1
    assert client.post(f"/api/card-scanner/cards/{carta['id']}/ebay", headers=admin_headers).status_code == 200
    info = client.get(f"/api/articles/{art_id}/ebay/preview", headers=admin_headers).json()
    assert info["collection_ebay_url"]


def test_site_page_links_to_the_price_guide_of_the_same_card(client, admin_headers, db_session):
    """Dalla pagina dell'articolo alla guida prezzi della stessa carta, dal
    blueprint della carta della collezione; senza guida, niente link."""
    from datetime import datetime, timezone
    from models.db import PriceGuideCard, PriceGuideSet
    carta = _carta_confermata(client, admin_headers)
    art_id = client.post(f"/api/card-scanner/cards/{carta['id']}/site", headers=admin_headers).json()["article_id"]
    assert client.get(f"/api/articles/{art_id}").json()["price_guide_path"] is None

    bp = db_session.get(PersonalCard, carta["id"]).cardtrader_blueprint_id
    ora = datetime.now(timezone.utc)
    db_session.add(PriceGuideSet(id=1, slug="set-base", name_en="Base Set", updated_at=ora))
    db_session.add(PriceGuideCard(set_id=1, blueprint_id=bp, number="4", slug="charizard-4",
                                  name_en="Charizard", updated_at=ora))
    db_session.commit()
    assert client.get(f"/api/articles/{art_id}").json()["price_guide_path"] == "/prezzi-carte-pokemon/set-base/charizard-4"


def test_sold_card_page_lists_the_other_copies_on_sale(client, admin_headers, db_session):
    """Venduta una copia, la sua pagina indica le altre copie in vendita
    della stessa carta (stesso blueprint); anche quella di una in vendita
    indica le altre ("Disponibile anche in"), senza se stessa."""
    from models.db import Article, ArticleStatus
    prima = _carta_confermata(client, admin_headers)
    seconda = _carta_confermata(client, admin_headers)
    venduta = client.post(f"/api/card-scanner/cards/{prima['id']}/site", headers=admin_headers).json()["article_id"]
    in_vendita = client.post(f"/api/card-scanner/cards/{seconda['id']}/site", headers=admin_headers).json()["article_id"]
    assert [c["id"] for c in client.get(f"/api/articles/{in_vendita}").json()["other_copies"]] == [venduta]

    db_session.get(Article, venduta).status = ArticleStatus.SOLD
    db_session.commit()
    copie = client.get(f"/api/articles/{venduta}").json()["other_copies"]
    assert [c["id"] for c in copie] == [in_vendita]
    assert copie[0]["price"] == 4.40


def test_identical_cards_merge_into_one_with_the_quantity_everywhere(client, admin_headers, db_session, mondo_finto, monkeypatch):
    """Due copie identiche: si tiene quella con piu' canali, l'altra si
    ritira e si cancella, e la tenuta va a quantita' 2 su sito e CardTrader
    (anche dove era in vendita solo l'altra)."""
    from models.db import Article, ArticleStatus
    from utils import cardtrader_client as ct
    aggiornati = []
    monkeypatch.setattr(ct, "update_product", lambda pid, **kw: aggiornati.append((pid, kw)))
    tolti = []
    monkeypatch.setattr(ct, "delete_product", lambda pid: tolti.append(pid))
    a = _carta_confermata(client, admin_headers)
    b = _carta_confermata(client, admin_headers)
    client.post(f"/api/card-scanner/cards/{a['id']}/site", headers=admin_headers)
    client.post(f"/api/card-scanner/cards/{a['id']}/cardtrader", headers=admin_headers)
    art_b = client.post(f"/api/card-scanner/cards/{b['id']}/site", headers=admin_headers).json()["article_id"]

    gruppi = client.get("/api/card-scanner/duplicates", headers=admin_headers).json()
    assert len(gruppi) == 1
    assert [c["id"] for c in gruppi[0]["carte"]] == [a["id"], b["id"]]   # prima quella con piu' canali
    assert gruppi[0]["carte"][0]["canali"] == ["sito", "cardtrader"]

    r = client.post("/api/card-scanner/merge", headers=admin_headers, json={"card_ids": [b["id"], a["id"]]})
    assert r.status_code == 200, r.text
    assert r.json() == {"card_id": a["id"], "quantity": 2, "accorpate": [b["id"]],
                        "canali": ["cardtrader", "sito"], "avvisi": {}}
    db_session.expire_all()
    assert db_session.get(PersonalCard, b["id"]) is None
    assert db_session.get(Article, art_b).status == ArticleStatus.ARCHIVED
    tenuta = db_session.get(PersonalCard, a["id"])
    assert tenuta.quantity == 2 and tenuta.article.quantity == 2
    assert aggiornati[-1][1]["quantity"] == 2
    assert client.get("/api/card-scanner/duplicates", headers=admin_headers).json() == []


def test_cards_in_different_condition_are_not_merged(client, admin_headers, db_session):
    a = _carta_confermata(client, admin_headers)
    b = _carta_confermata(client, admin_headers)
    db_session.get(PersonalCard, b["id"]).condition = "Poor"
    db_session.commit()
    assert client.get("/api/card-scanner/duplicates", headers=admin_headers).json() == []
    r = client.post("/api/card-scanner/merge", headers=admin_headers, json={"card_ids": [a["id"], b["id"]]})
    assert r.status_code == 400 and "identiche" in r.json()["detail"]


def test_merge_stops_if_a_marketplace_does_not_answer(client, admin_headers, db_session, monkeypatch):
    """Se CardTrader non risponde ritirando la copia, la copia resta com'e'
    (in vendita e in collezione) e la tenuta non cambia."""
    from utils import cardtrader_client as ct
    a = _carta_confermata(client, admin_headers)
    b = _carta_confermata(client, admin_headers)
    client.post(f"/api/card-scanner/cards/{a['id']}/site", headers=admin_headers)
    client.post(f"/api/card-scanner/cards/{a['id']}/cardtrader", headers=admin_headers)
    db_session.get(PersonalCard, b["id"]).cardtrader_product_id = 888
    db_session.commit()

    def giu(pid):
        raise ct.CardTraderError("CardTrader non risponde", status=503)
    monkeypatch.setattr(ct, "delete_product", giu)
    r = client.post("/api/card-scanner/merge", headers=admin_headers, json={"card_ids": [a["id"], b["id"]]})
    assert r.status_code == 400 and "ritirare la carta" in r.json()["detail"]
    db_session.expire_all()
    assert db_session.get(PersonalCard, b["id"]).cardtrader_product_id == 888
    assert db_session.get(PersonalCard, a["id"]).quantity == 1


def test_identical_cards_not_yet_on_sale_are_merged_too(client, admin_headers, db_session, monkeypatch):
    """Anche tra quelle da mettere in vendita: accorpate restano una, non
    in vendita, con la quantita' sommata (nessun canale da toccare)."""
    from utils import cardtrader_client as ct
    chiamate = []
    monkeypatch.setattr(ct, "create_product", lambda **kw: chiamate.append(kw))
    a = _carta_confermata(client, admin_headers)
    b = _carta_confermata(client, admin_headers)
    c = _carta_confermata(client, admin_headers)
    gruppi = client.get("/api/card-scanner/duplicates", headers=admin_headers).json()
    assert [x["canali"] for x in gruppi[0]["carte"]] == [[], [], []]

    r = client.post("/api/card-scanner/merge", headers=admin_headers,
                    json={"card_ids": [a["id"], b["id"], c["id"]]})
    assert r.status_code == 200, r.text
    assert r.json()["quantity"] == 3 and r.json()["canali"] == []
    assert chiamate == []
    db_session.expire_all()
    tenuta = db_session.get(PersonalCard, a["id"])
    assert tenuta.quantity == 3 and tenuta.article_id is None


def test_identical_cards_in_an_ebay_variations_listing_are_merged(client, admin_headers, db_session, monkeypatch):
    """Copie nell'inserzione eBay con varianti: si tiene quella nel gruppo
    (anche se un'altra ha piu' canali), alla copia si toglie la voce, e la
    voce tenuta si riscrive con la quantita' nuova."""
    from utils import ebay_variations
    tolte, riscritte = [], []

    def togli(db, card):
        tolte.append(card.id)
        card.ebay_group_key = card.ebay_listing_id = card.ebay_offer_id = None
        db.commit()
    monkeypatch.setattr(ebay_variations, "remove_card", togli)
    monkeypatch.setattr(ebay_variations, "stato_voci", lambda db, card: ({}, {}))
    monkeypatch.setattr(ebay_variations, "aggiorna_voce", lambda db, card, prima: riscritte.append((card.id, card.quantity)))
    nel_gruppo = _carta_confermata(client, admin_headers)
    copia = _carta_confermata(client, admin_headers)
    sola = _carta_confermata(client, admin_headers)
    client.post(f"/api/card-scanner/cards/{sola['id']}/site", headers=admin_headers)
    client.post(f"/api/card-scanner/cards/{sola['id']}/cardtrader", headers=admin_headers)
    for c in (nel_gruppo, copia):
        card = db_session.get(PersonalCard, c["id"])
        card.ebay_group_key, card.ebay_listing_id = "NN-GRP-1", "LST9"
    db_session.commit()

    gruppi = client.get("/api/card-scanner/duplicates", headers=admin_headers).json()
    assert gruppi[0]["carte"][0]["id"] == nel_gruppo["id"]
    assert all(c["bloccata"] == "" for c in gruppi[0]["carte"])

    r = client.post("/api/card-scanner/merge", headers=admin_headers,
                    json={"card_ids": [sola["id"], copia["id"], nel_gruppo["id"]]})
    assert r.status_code == 200, r.text
    assert r.json()["card_id"] == nel_gruppo["id"] and r.json()["quantity"] == 3
    assert r.json()["avvisi"] == {}
    assert tolte == [copia["id"]]
    assert riscritte == [(nel_gruppo["id"], 3)]
    db_session.expire_all()
    tenuta = db_session.get(PersonalCard, nel_gruppo["id"])
    assert tenuta.ebay_group_key == "NN-GRP-1" and tenuta.article.quantity == 3


def test_next_copy_of_a_card_in_an_ebay_variations_listing_updates_its_entry(
        client, admin_headers, db_session, monkeypatch):
    """Staryu 65_02 su una carta nell'inserzione eBay con varianti: la sua
    voce si riscrive con la quantita' 2 (prima restava a 1 su eBay)."""
    from utils import ebay_variations
    riscritte = []
    monkeypatch.setattr(ebay_variations, "stato_voci", lambda db, card: ({}, {}))
    monkeypatch.setattr(ebay_variations, "aggiorna_voce",
                        lambda db, card, prima: riscritte.append((card.id, card.quantity)))
    prima = client.post(f"/api/card-scanner/scans/{_carica(client, admin_headers, '65_001.jpg').json()['id']}/confirm",
                        json={"blueprint_id": 10}, headers=admin_headers).json()
    card = db_session.get(PersonalCard, prima["id"])
    card.ebay_group_key, card.ebay_listing_id = "NN-GRP-1", "LST9"
    db_session.commit()
    seconda = client.post(f"/api/card-scanner/scans/{_carica(client, admin_headers, '65_002.jpg').json()['id']}/confirm",
                          json={"blueprint_id": 10}, headers=admin_headers).json()
    assert seconda["id"] == prima["id"] and seconda["quantity"] == 2
    assert riscritte == [(prima["id"], 2)]


def test_same_file_name_days_later_is_a_new_card_not_a_reload(client, admin_headers, db_session):
    """69.jpg confermato due settimane fa e 69.jpg oggi: e' un'altra carta
    (un Weedle 1a edizione dopo un Weedle normale), non la cartella
    ricaricata. Due copie della stessa carta in foto si somigliano quanto
    lo stesso file."""
    from datetime import datetime, timedelta, timezone
    from models.db import CardScan
    primo = _carica(client, admin_headers, "69.jpg").json()
    client.post(f"/api/card-scanner/scans/{primo['id']}/confirm", json={"blueprint_id": 10}, headers=admin_headers)
    db_session.get(CardScan, primo["id"]).created_at = datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(days=14)
    db_session.commit()
    assert _carica(client, admin_headers, "69.jpg").json()["status"] == "PENDING"


def test_scan_discarded_as_duplicate_can_be_restored(client, admin_headers):
    primo = _carica(client, admin_headers, "48_NM.jpg").json()
    di_nuovo = _carica(client, admin_headers, "48_NM.jpg").json()
    assert di_nuovo["status"] == "DISCARDED" and "48_NM_02.jpg" in di_nuovo["error"]
    r = client.post(f"/api/card-scanner/scans/{di_nuovo['id']}/restore", headers=admin_headers)
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "PENDING" and r.json()["error"] is None
    assert client.post(f"/api/card-scanner/scans/{primo['id']}/restore", headers=admin_headers).status_code == 409


def test_first_edition_only_from_the_file_name(client, admin_headers, monkeypatch):
    """Anche se lo scan "vede" il timbro, la carta e' 1a edizione solo con
    1ed nel nome del file: la stima dava si' a carte che non lo erano."""
    from utils import card_features
    monkeypatch.setattr(card_features, "analyze", lambda *a, **kw: {
        "supports": {"reverse": True, "first_edition": True},
        "first_edition": {"value": True, "score": 0.9, "calibrated": True},
        "condition": {"value": "Slightly Played"}})
    senza = _carica(client, admin_headers, "4_SP.jpg").json()
    assert senza["features"]["first_edition"]["value"] is False
    carta = client.post(f"/api/card-scanner/scans/{senza['id']}/confirm", json={"blueprint_id": 10},
                        headers=admin_headers).json()
    assert carta["first_edition"] is False
    con = _carica(client, admin_headers, "4_1ed_SP.jpg").json()
    carta = client.post(f"/api/card-scanner/scans/{con['id']}/confirm", json={"blueprint_id": 10},
                        headers=admin_headers).json()
    assert carta["first_edition"] is True


def test_scan_says_the_card_is_already_in_the_collection_and_can_be_added_as_copy(client, admin_headers):
    """62.jpg senza "_02": il pannello sa che la carta c'e' gia' (per
    avvisare), e "Aggiungi come copia" alza la quantita' invece di crearne
    un'altra."""
    prima = _carta_confermata(client, admin_headers)
    scan = _carica(client, admin_headers, "62.jpg").json()
    copie = scan["in_collezione"]["10"]
    assert [(c["id"], c["quantity"]) for c in copie] == [(prima["id"], 1)]
    carta = client.post(f"/api/card-scanner/scans/{scan['id']}/confirm",
                        json={"blueprint_id": 10, "come_copia": True}, headers=admin_headers).json()
    assert carta["id"] == prima["id"] and carta["quantity"] == 2


def test_hand_written_title_survives_republishing(client, admin_headers, db_session):
    """Lo Spearow con "EX" scritto a mano nel titolo: aggiornando la carta
    (quantita', prezzo) il titolo resta; rimesso come quello automatico,
    torna a seguire la carta."""
    carta = _carta_confermata(client, admin_headers)
    art_id = client.post(f"/api/card-scanner/cards/{carta['id']}/site", headers=admin_headers).json()["article_id"]
    automatico = client.get(f"/api/articles/{art_id}").json()["titolo_automatico"]

    r = client.patch(f"/api/articles/{art_id}", headers=admin_headers, json={"title": "Durant ex (IT, EX)"})
    assert r.status_code == 200, r.text
    assert client.get(f"/api/articles/{art_id}").json()["titolo_a_mano"] is True
    client.post(f"/api/card-scanner/cards/{carta['id']}/site", headers=admin_headers)
    assert client.get(f"/api/articles/{art_id}").json()["title"] == "Durant ex (IT, EX)"

    client.patch(f"/api/articles/{art_id}", headers=admin_headers, json={"title": automatico})
    assert client.get(f"/api/articles/{art_id}").json()["titolo_a_mano"] is False


def test_lucas_copies_live_in_the_same_card_and_article(client, admin_headers, db_session):
    """Impostazione "Carte di Luca": la copia e' sua ma nella stessa carta
    (e nello stesso articolo) delle nostre, contata a parte."""
    from models.db import Article, PersonalCard
    scan = _carica(client, admin_headers).json()
    carta = client.post(f"/api/card-scanner/scans/{scan['id']}/confirm",
                        json={"blueprint_id": 10, "di_luca": True}, headers=admin_headers).json()
    assert (carta["copie_luca"], carta["owned_by"]) == (1, None)
    art_id = client.post(f"/api/card-scanner/cards/{carta['id']}/site", headers=admin_headers).json()["article_id"]
    assert db_session.get(Article, art_id).carta_luca is True

    nostra = _carica(client, admin_headers).json()
    seconda = client.post(f"/api/card-scanner/scans/{nostra['id']}/confirm",
                          json={"blueprint_id": 10, "price_now": False, "come_copia": True},
                          headers=admin_headers).json()
    assert seconda["id"] == carta["id"]
    db_session.expire_all()
    card = db_session.get(PersonalCard, carta["id"])
    assert (card.quantity, card.copie_luca) == (2, 1)
    assert db_session.get(Article, art_id).quantity == 2


def test_cards_marked_as_lucas_in_bulk(client, admin_headers, db_session):
    from models.db import Article, PersonalCard
    a, b = _carta_confermata(client, admin_headers), _carta_confermata(client, admin_headers)
    art_id = client.post(f"/api/card-scanner/cards/{a['id']}/site", headers=admin_headers).json()["article_id"]
    r = client.post("/api/card-scanner/cards/luca", json={"ids": [a["id"], b["id"]], "di_luca": True},
                    headers=admin_headers)
    assert r.status_code == 200 and r.json() == {"aggiornate": 2}
    db_session.expire_all()
    assert [db_session.get(PersonalCard, x["id"]).copie_luca for x in (a, b)] == [1, 1]
    assert db_session.get(Article, art_id).carta_luca is True
    client.post("/api/card-scanner/cards/luca", json={"ids": [a["id"]], "di_luca": False}, headers=admin_headers)
    db_session.expire_all()
    assert db_session.get(PersonalCard, a["id"]).copie_luca == 0
    assert db_session.get(Article, art_id).carta_luca is False


def test_lucas_copies_are_sold_first_and_their_end_is_announced(client, admin_headers, db_session, monkeypatch):
    """3 copie, 2 di Luca. Vendute 1 poi 1: sono le sue, e alla seconda
    arriva l'avviso che le sue sono finite. Poi l'ultima, nostra."""
    from models.db import Article, PersonalCard
    from utils import card_listing as cl, notify
    avvisi = []
    monkeypatch.setattr(notify, "invia", lambda titolo, testo, **kw: avvisi.append((titolo, testo)))
    carta = _carta_confermata(client, admin_headers)
    art_id = client.post(f"/api/card-scanner/cards/{carta['id']}/site", headers=admin_headers).json()["article_id"]
    card = db_session.get(PersonalCard, carta["id"])
    card.quantity, card.copie_luca = 3, 2
    db_session.commit()

    cl.vendita_parziale(db_session, card, "cardtrader", 1, 4.0)
    assert (card.quantity, card.copie_luca) == (2, 1) and avvisi == []
    cl.vendita_parziale(db_session, card, "ebay", 1, 4.5)
    assert (card.quantity, card.copie_luca) == (1, 0)
    assert avvisi and avvisi[0][0] == "Carte di Luca finite" and "Ne restano 1 nostre" in avvisi[0][1]
    db_session.expire_all()
    assert db_session.get(Article, art_id).carta_luca is False
    vendute = db_session.query(PersonalCard).filter(PersonalCard.copia_di == card.id).all()
    assert [(v.owned_by, v.quantity, v.sold_platform) for v in vendute] == [("Luca", 1, "cardtrader"),
                                                                           ("Luca", 1, "ebay")]


def test_mixed_sale_splits_lucas_copies_from_ours(client, admin_headers, db_session, monkeypatch):
    """Vendute 3 copie insieme, una sola di Luca: una venduta sua, due nostre.
    E venduta tutta la carta (2 copie, 1 sua): la sua a parte."""
    from models.db import PersonalCard
    from utils import card_listing as cl, notify
    monkeypatch.setattr(notify, "invia", lambda *a, **kw: True)
    card = db_session.get(PersonalCard, _carta_confermata(client, admin_headers)["id"])
    card.quantity, card.copie_luca = 4, 1
    db_session.commit()
    cl.vendita_parziale(db_session, card, "sito", 3, 5.0)
    vendute = db_session.query(PersonalCard).filter(PersonalCard.copia_di == card.id).order_by(PersonalCard.id).all()
    assert [(v.owned_by, v.quantity) for v in vendute] == [("Luca", 1), (None, 2)]
    assert (card.quantity, card.copie_luca) == (1, 0)

    altra = db_session.get(PersonalCard, _carta_confermata(client, admin_headers)["id"])
    altra.quantity, altra.copie_luca = 2, 1
    altra.status, altra.sold_platform, altra.sale_price = "SOLD", "vinted", 9
    db_session.commit()
    cl.vendita_totale_luca(db_session, altra)
    sua = db_session.query(PersonalCard).filter(PersonalCard.copia_di == altra.id).one()
    assert (sua.owned_by, sua.quantity, sua.status, sua.sold_platform) == ("Luca", 1, "SOLD", "vinted")
    assert (altra.quantity, altra.copie_luca, altra.owned_by) == (1, 0, None)


def test_lucas_copies_set_by_hand_never_exceed_the_quantity(client, admin_headers, db_session):
    from models.db import Article
    carta = _carta_confermata(client, admin_headers)
    art_id = client.post(f"/api/card-scanner/cards/{carta['id']}/site", headers=admin_headers).json()["article_id"]
    r = client.patch(f"/api/card-scanner/cards/{carta['id']}", json={"quantity": 3, "copie_luca": 2},
                     headers=admin_headers)
    assert r.status_code == 200, r.text
    assert (r.json()["card"]["quantity"], r.json()["card"]["copie_luca"]) == (3, 2)
    db_session.expire_all()
    assert db_session.get(Article, art_id).carta_luca is True
    r = client.patch(f"/api/card-scanner/cards/{carta['id']}", json={"quantity": 1}, headers=admin_headers)
    assert r.json()["card"]["copie_luca"] == 1


def test_purchase_cost_at_confirm_defaults_to_zero_and_averages_on_copies(client, admin_headers, db_session):
    from models.db import PersonalCard
    senza = _carica(client, admin_headers).json()
    carta = client.post(f"/api/card-scanner/scans/{senza['id']}/confirm",
                        json={"blueprint_id": 10, "price_now": False}, headers=admin_headers).json()
    assert float(carta["purchase_cost"]) == 0
    seconda = _carica(client, admin_headers).json()
    client.post(f"/api/card-scanner/scans/{seconda['id']}/confirm",
                json={"blueprint_id": 10, "price_now": False, "come_copia": True, "purchase_cost": 1.0},
                headers=admin_headers)
    db_session.expire_all()
    card = db_session.get(PersonalCard, carta["id"])
    assert card.quantity == 2 and float(card.purchase_cost) == 0.5
    r = client.patch(f"/api/card-scanner/cards/{card.id}", json={"purchase_cost": 2}, headers=admin_headers)
    assert float(r.json()["card"]["purchase_cost"]) == 2
