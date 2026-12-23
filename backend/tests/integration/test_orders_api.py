"""Ordini: spedizione sempre addebitata, token pubblico e stato per il carrello."""
import pytest


@pytest.fixture()
def published_article(client, admin_headers, admin_user):
    return client.post(
        "/api/articles/",
        headers=admin_headers,
        json={
            "user_id": admin_user.id,
            "title": "Game Boy Pocket", "price": 40, "currency": "EUR",
            "condition": "USED", "status": "PUBLISHED", "quantity": 1,
            "shipping_price": 7,
        },
    ).json()


def _payload(article_id, **extra):
    base = {
        "buyer_name": "Mario Rossi", "buyer_email": "mario@test.it",
        # Si spedisce solo a locker: i campi ship_* sono l'indirizzo DEL
        # locker, compilato dalla mappa, non quello di casa del compratore.
        "inpost_point_id": "IT12345",
        "inpost_point_name": "Locker InPost - Conad Livorno",
        "ship_street": "Via Grande 10", "ship_city": "Livorno",
        "ship_postal_code": "57123",
        "items": [{"article_id": article_id, "quantity": 1}],
        "adult_confirmed": True,
    }
    base.update(extra)
    return base


def test_shipping_follows_the_bands(client, published_article):
    """La consegna a mano gratuita non esiste piu' (anche da un CAP che prima
    era agevolato, 57xxx = Livorno) e la spedizione segue gli scaglioni sul
    totale, non piu' il prezzo di spedizione del singolo articolo."""
    r = client.post("/api/orders/", json=_payload(published_article["id"]))
    assert r.status_code == 201, r.text
    body = r.json()
    # Articolo da 40 €: sotto i 50 € non si assicura → 6,21 + 4% (1,60) = 7,81.
    # Non i 7 € del vecchio campo spedizione dell'articolo.
    assert float(body["shipping_total"]) == 7.81
    assert float(body["grand_total"]) == 47.81
    assert body["hand_exchange"] is False


def test_hand_exchange_flag_is_ignored(client, published_article):
    """Un client vecchio (o un curioso) che manda ancora hand_exchange=true
    non deve ottenere la spedizione gratis."""
    r = client.post(
        "/api/orders/",
        json=_payload(published_article["id"], hand_exchange=True),
    )
    assert r.status_code == 201, r.text
    assert float(r.json()["shipping_total"]) == 7.81
    assert r.json()["hand_exchange"] is False


def test_create_returns_public_token(client, published_article):
    r = client.post("/api/orders/", json=_payload(published_article["id"]))
    token = r.json()["public_token"]
    assert token and len(token) >= 16


def test_admin_list_has_public_token(client, admin_headers, published_article):
    """Il pannello compone col token il link della recensione da mandare a
    mano (quello dell'email di invito)."""
    created = client.post("/api/orders/", json=_payload(published_article["id"])).json()
    lista = client.get("/api/orders/", headers=admin_headers).json()
    ordine = next(o for o in lista if o["id"] == created["id"])
    assert ordine["public_token"] == created["public_token"]


def test_status_endpoint_requires_matching_token(client, published_article):
    created = client.post("/api/orders/", json=_payload(published_article["id"])).json()
    oid, token = created["id"], created["public_token"]

    r = client.get(f"/api/orders/{oid}/status", params={"token": token})
    assert r.status_code == 200
    assert r.json() == {
        "id": oid, "status": "PENDING", "paid": False, "cancelled": False,
    }

    # Token sbagliato: 404 come un ordine inesistente (niente enumerazione)
    r = client.get(f"/api/orders/{oid}/status", params={"token": "x" * 32})
    assert r.status_code == 404

    # Senza token non si passa
    assert client.get(f"/api/orders/{oid}/status").status_code == 422


def test_status_flips_to_paid_after_admin_confirms(
    client, admin_headers, published_article,
):
    """E' questo il segnale che fa svuotare il carrello lato frontend."""
    created = client.post("/api/orders/", json=_payload(published_article["id"])).json()
    oid, token = created["id"], created["public_token"]

    client.patch(
        f"/api/orders/{oid}", headers=admin_headers, json={"status": "PAID"},
    )
    body = client.get(f"/api/orders/{oid}/status", params={"token": token}).json()
    assert body["paid"] is True
    assert body["status"] == "PAID"


def test_cancelled_order_is_flagged_not_paid(
    client, admin_headers, published_article,
):
    created = client.post("/api/orders/", json=_payload(published_article["id"])).json()
    oid, token = created["id"], created["public_token"]

    client.patch(
        f"/api/orders/{oid}", headers=admin_headers, json={"status": "CANCELLED"},
    )
    body = client.get(f"/api/orders/{oid}/status", params={"token": token}).json()
    assert body["paid"] is False
    assert body["cancelled"] is True


# ───────────────── Prenotazione articolo ─────────────────
# Finche' l'ordine e' in attesa il pezzo esce dal catalogo: non e' venduto,
# ma nessun altro deve poterlo comprare.

def _is_in_public_catalog(client, article_id) -> bool:
    items = client.get("/api/articles/?status=PUBLISHED&limit=100").json()["items"]
    return any(a["id"] == article_id for a in items)


def test_order_takes_the_article_out_of_the_catalog(client, published_article):
    aid = published_article["id"]
    assert _is_in_public_catalog(client, aid) is True

    client.post("/api/orders/", json=_payload(aid))

    assert _is_in_public_catalog(client, aid) is False
    # Non e' venduto: e' solo impegnato
    detail = client.get(f"/api/articles/{aid}").json()
    assert detail["status"] == "PUBLISHED"
    assert detail["reserved"] is True


def test_admin_still_sees_reserved_articles(client, published_article):
    aid = published_article["id"]
    client.post("/api/orders/", json=_payload(aid))

    items = client.get(
        "/api/articles/?limit=100&include_reserved=true"
    ).json()["items"]
    assert any(a["id"] == aid and a["reserved"] for a in items)


def test_second_buyer_is_refused(client, published_article):
    """Il pezzo e' unico: il secondo che prova si becca un 409, non un
    secondo ordine sullo stesso oggetto."""
    aid = published_article["id"]
    assert client.post("/api/orders/", json=_payload(aid)).status_code == 201

    second = client.post(
        "/api/orders/",
        json=_payload(aid) | {"buyer_email": "altro@test.it"},
    )
    assert second.status_code == 409
    assert "ordinato" in second.json()["detail"].lower()


def test_paid_order_sells_the_article(client, admin_headers, published_article):
    aid = published_article["id"]
    created = client.post("/api/orders/", json=_payload(aid)).json()

    client.patch(
        f"/api/orders/{created['id']}", headers=admin_headers,
        json={"status": "PAID"},
    )
    detail = client.get(f"/api/articles/{aid}").json()
    assert detail["status"] == "SOLD"
    assert detail["reserved"] is False


def test_cancelled_order_puts_the_article_back_on_sale(
    client, admin_headers, published_article,
):
    aid = published_article["id"]
    created = client.post("/api/orders/", json=_payload(aid)).json()
    assert _is_in_public_catalog(client, aid) is False

    client.patch(
        f"/api/orders/{created['id']}", headers=admin_headers,
        json={"status": "CANCELLED"},
    )
    assert _is_in_public_catalog(client, aid) is True
    detail = client.get(f"/api/articles/{aid}").json()
    assert detail["status"] == "PUBLISHED"
    assert detail["reserved"] is False


def test_release_after_cancel_lets_someone_else_buy(
    client, admin_headers, published_article,
):
    """Il giro completo: ordine abbandonato, annullato, e il pezzo torna
    comprabile da un altro."""
    aid = published_article["id"]
    first = client.post("/api/orders/", json=_payload(aid)).json()
    client.patch(
        f"/api/orders/{first['id']}", headers=admin_headers,
        json={"status": "CANCELLED"},
    )
    second = client.post(
        "/api/orders/", json=_payload(aid) | {"buyer_email": "altro@test.it"},
    )
    assert second.status_code == 201, second.text


def test_free_shipping_over_the_threshold(client, admin_headers, admin_user):
    """Dai 200 € la spedizione sparisce: e' la promessa fatta in home."""
    pricey = client.post(
        "/api/articles/",
        headers=admin_headers,
        json={
            "user_id": admin_user.id,
            "title": "Console da collezione", "price": 250, "currency": "EUR",
            "condition": "USED", "status": "PUBLISHED", "quantity": 1,
            "shipping_price": 12,
        },
    ).json()

    body = client.post("/api/orders/", json=_payload(pricey["id"])).json()
    assert float(body["shipping_total"]) == 0.0
    assert float(body["grand_total"]) == 250.0


def test_shipping_is_computed_on_the_whole_order(
    client, admin_headers, admin_user,
):
    """Lo scaglione guarda il totale del carrello, non i singoli pezzi: due
    articoli da 60 € fanno 120 €, che e' sopra la soglia dell'assicurazione:
    una sola spedizione assicurata, non due."""
    def make(title, price):
        return client.post(
            "/api/articles/", headers=admin_headers,
            json={
                "user_id": admin_user.id, "title": title, "price": price,
                "currency": "EUR", "condition": "USED", "status": "PUBLISHED",
                "quantity": 1,
            },
        ).json()

    a, b = make("Primo", 50), make("Secondo", 50)
    body = client.post("/api/orders/", json={
        "buyer_name": "Mario Rossi", "buyer_email": "mario@test.it",
        "inpost_point_id": "IT12345",
        "ship_street": "Via Grande 10", "ship_city": "Livorno",
        "ship_postal_code": "57123",
        "items": [
            {"article_id": a["id"], "quantity": 1},
            {"article_id": b["id"], "quantity": 1},
        ],
        "adult_confirmed": True,
    }).json()

    # 100 € → base 6,21 + 4% (4,00) = 10,21, piu' assicurazione 5,90 (attiva
    # di default sopra i 50 €) = 16,11; ogni pezzo da solo, 50 €, ne costerebbe 8,21 + 5,90
    assert float(body["subtotal"]) == 100.0
    assert float(body["shipping_total"]) == 16.11
    assert body["insured"] is True


# ───────────────── Locker InPost ─────────────────

def _without_locker(article_id):
    payload = _payload(article_id)
    del payload["inpost_point_id"]
    del payload["inpost_point_name"]
    return payload


def test_without_inpost_token_the_order_goes_through_without_a_locker(
    client, published_article, monkeypatch,
):
    """Senza token InPost il sito ripiega sulla consegna a domicilio: se
    bloccassimo l'ordine, nessuno potrebbe comprare mentre si aspetta il
    contratto con InPost."""
    monkeypatch.delenv("INPOST_GEOWIDGET_TOKEN", raising=False)

    r = client.post("/api/orders/", json=_without_locker(published_article["id"]))
    assert r.status_code == 201, r.text
    assert r.json()["inpost_point_id"] is None


def test_with_inpost_token_the_locker_becomes_mandatory(
    client, admin_headers, admin_user, monkeypatch,
):
    """Con la mappa attiva si spedisce solo a locker: senza punto scelto
    l'ordine viene rifiutato (articolo nuovo, cosi' il 400 non si confonde
    con il 409 della prenotazione)."""
    monkeypatch.setenv("INPOST_GEOWIDGET_TOKEN", "tok-test")
    fresh = client.post(
        "/api/articles/", headers=admin_headers,
        json={
            "user_id": admin_user.id, "title": "Pezzo libero", "price": 20,
            "currency": "EUR", "condition": "USED", "status": "PUBLISHED",
            "quantity": 1,
        },
    ).json()

    r = client.post("/api/orders/", json=_without_locker(fresh["id"]))
    assert r.status_code == 400, r.text
    assert "locker" in r.json()["detail"].lower()

    # Con il locker scelto, lo stesso articolo si ordina senza problemi
    ok = client.post("/api/orders/", json=_payload(fresh["id"]))
    assert ok.status_code == 201, ok.text


def test_locker_is_saved_on_the_order(client, published_article):
    body = client.post("/api/orders/", json=_payload(published_article["id"])).json()
    assert body["inpost_point_id"] == "IT12345"
    assert body["inpost_point_name"] == "Locker InPost - Conad Livorno"
    # ship_* e' l'indirizzo del locker: e' li' che va il pacco
    assert body["ship_city"] == "Livorno"
    assert body["ship_postal_code"] == "57123"


# ───────────────── Assicurazione spedizione ─────────────────

def test_not_insured_below_fifty_even_if_asked(client, published_article):
    """Articolo da 40 €: sotto i 50 € la spedizione non e' assicurata, e un
    client che chiede insured=true non cambia niente (non e' una scelta)."""
    body = client.post("/api/orders/", json=_payload(published_article["id"]) | {"insured": True}).json()
    assert body["insured"] is False
    assert float(body["insurance_fee"]) == 0.0
    assert float(body["shipping_total"]) == 7.81


def test_insured_from_fifty_unless_the_buyer_opts_out(client, admin_headers, admin_user):
    """Dai 50 € la spedizione e' assicurata (5,90 € in piu'), ma il
    compratore puo' togliere la spunta."""
    art = client.post(
        "/api/articles/", headers=admin_headers,
        json={
            "user_id": admin_user.id, "title": "Console", "price": 100,
            "currency": "EUR", "condition": "USED", "status": "PUBLISHED",
            "quantity": 1,
        },
    ).json()

    body = client.post("/api/orders/", json=_payload(art["id"])).json()
    assert body["insured"] is True
    assert float(body["shipping_total"]) == 16.11   # 10,21 + 5,90
    senza = {"id": body["id"], "token": body["public_token"]}
    body = client.post(
        "/api/orders/", json=_payload(art["id"]) | {"insured": False, "sostituisce": senza},
    ).json()
    assert body["insured"] is False
    assert float(body["shipping_total"]) == 10.21


def test_free_shipping_orders_are_always_insured(
    client, admin_headers, admin_user,
):
    """Sopra i 250 € la spedizione e' gratis E assicurata: un pacco di quel
    valore non lo mandiamo scoperto, e il premio lo paghiamo noi."""
    art = client.post(
        "/api/articles/", headers=admin_headers,
        json={
            "user_id": admin_user.id, "title": "Pezzo raro", "price": 300,
            "currency": "EUR", "condition": "USED", "status": "PUBLISHED",
            "quantity": 1,
        },
    ).json()

    body = client.post(
        "/api/orders/", json=_payload(art["id"]) | {"insured": False},
    ).json()
    # La rinuncia viene ignorata: resta assicurato, ma non costa nulla
    assert body["insured"] is True
    assert float(body["insurance_fee"]) == 0.0
    assert float(body["shipping_total"]) == 0.0


def test_free_shipping_switch_zeroes_everything(
    client, admin_headers, published_article,
):
    """L'interruttore di /admin/impostazioni azzera la riga spedizione, premio
    assicurativo compreso: e' una promozione, non uno sconto per ordine."""
    # Prima: tariffa normale
    before = client.post("/api/orders/", json=_payload(published_article["id"]))
    assert float(before.json()["shipping_total"]) == 7.81

    client.put(
        "/api/settings/", headers=admin_headers,
        json={"values": {"free_shipping_all": "true"}},
    )
    # L'articolo e' prenotato dal primo ordine: ne serve un altro
    art = client.post(
        "/api/articles/", headers=admin_headers,
        json={
            "user_id": 1, "title": "Secondo pezzo", "price": 120,
            "currency": "EUR", "condition": "USED", "status": "PUBLISHED",
            "quantity": 1,
        },
    ).json()

    body = client.post(
        "/api/orders/", json=_payload(art["id"]) | {"insured": True},
    ).json()
    assert float(body["shipping_total"]) == 0.0
    assert float(body["insurance_fee"]) == 0.0
    assert float(body["grand_total"]) == 120.0


# ───────────────── Spedizione e chiusura ─────────────────

def _paid_order(client, admin_headers, published_article):
    o = client.post("/api/orders/", json=_payload(published_article["id"])).json()
    client.patch(f"/api/orders/{o['id']}", headers=admin_headers,
                 json={"status": "PAID"})
    return o["id"]


def test_cannot_ship_without_tracking(
    client, admin_headers, published_article,
):
    """Un pacco partito e non tracciabile e' un problema che si scopre
    tardi: senza codice non si marca spedito."""
    oid = _paid_order(client, admin_headers, published_article)

    r = client.patch(f"/api/orders/{oid}", headers=admin_headers,
                     json={"status": "SHIPPED"})
    assert r.status_code == 400
    assert "tracciamento" in r.json()["detail"].lower()
    assert client.get(f"/api/orders/{oid}", headers=admin_headers).json()["status"] == "PAID"


def test_tracking_and_shipped_in_one_call(
    client, admin_headers, published_article,
):
    """Codice e stato si possono mandare insieme: e' il gesto naturale."""
    oid = _paid_order(client, admin_headers, published_article)

    r = client.patch(f"/api/orders/{oid}", headers=admin_headers, json={
        "status": "SHIPPED",
        "tracking_carrier": "BRT",
        "tracking_code": "ABC123456789",
        "tracking_url": "https://vas.brt.it/vas/sped_det_show.hsm?ChiSono=ABC123456789",
    })
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["status"] == "SHIPPED"
    assert body["tracking_code"] == "ABC123456789"
    assert body["tracking_url"].startswith("https://vas.brt.it/")
    assert body["shipped_at"] is not None


def test_completed_only_after_shipped(
    client, admin_headers, published_article,
):
    oid = _paid_order(client, admin_headers, published_article)

    # Da PAGATO non si salta a COMPLETATO
    r = client.patch(f"/api/orders/{oid}", headers=admin_headers,
                     json={"status": "COMPLETED"})
    assert r.status_code == 400
    assert "spedito" in r.json()["detail"].lower()

    client.patch(f"/api/orders/{oid}", headers=admin_headers,
                 json={"status": "SHIPPED", "tracking_code": "XYZ999"})
    r = client.patch(f"/api/orders/{oid}", headers=admin_headers,
                     json={"status": "COMPLETED"})
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "COMPLETED"
    assert r.json()["completed_at"] is not None



def test_online_withdrawal(client, db_session, published_article, monkeypatch):
    """Recesso dal sito: solo con numero ed email di un ordine pagato;
    conferma di ricezione al cliente e recesso registrato tra i messaggi."""
    from models.db import Inquiry, Order, OrderStatus
    from utils import email as em
    inviate = []
    monkeypatch.setattr(em, "send_email", lambda **kw: inviate.append(kw) or True)

    order_id = client.post("/api/orders/", json=_payload(published_article["id"])).json()["id"]
    dati = {"order_id": order_id, "email": "MARIO@test.it", "name": "Mario Rossi"}
    assert client.post("/api/orders/withdrawal", json=dati).status_code == 404     # non ancora pagato

    db_session.get(Order, order_id).status = OrderStatus.PAID
    db_session.commit()
    assert client.post("/api/orders/withdrawal", json={**dati, "email": "altro@test.it"}).status_code == 404
    r = client.post("/api/orders/withdrawal", json=dati)
    assert r.status_code == 201, r.text

    ricevuta = next(m for m in inviate if m["to"] == "mario@test.it")
    assert f"ordine #{order_id}" in ricevuta["subject"] and "tutti gli articoli" in ricevuta["text_body"]
    registrato = db_session.query(Inquiry).filter(Inquiry.subject == f"Recesso ordine #{order_id}").one()
    assert "notifico il recesso" in registrato.message


def test_buying_needs_the_adult_declaration(client, db_session, published_article):
    """Acquisti riservati ai maggiorenni: senza la dichiarazione niente ordine,
    con la dichiarazione resta nel registro."""
    from models.db import ConsentRecord
    r = client.post("/api/orders/", json=_payload(published_article["id"], adult_confirmed=False))
    assert r.status_code == 400
    assert client.post("/api/orders/", json=_payload(published_article["id"])).status_code == 201
    riga = db_session.query(ConsentRecord).filter(ConsentRecord.finalita == "eta").one()
    assert (riga.email, riga.fonte, riga.testo) == ("mario@test.it", "checkout", "Dichiaro di essere maggiorenne.")


def test_paying_needs_the_order_token(client, published_article, monkeypatch):
    """Stripe e PayPal si avviano solo con il token pubblico dell'ordine: il
    numero d'ordine da solo non basta (si indovina)."""
    from types import SimpleNamespace
    from utils import paypal_client as pp
    from utils import stripe_client as sc
    monkeypatch.setattr(sc, "is_configured", lambda: True)
    monkeypatch.setattr(sc, "create_checkout_session", lambda o: SimpleNamespace(id="cs_1", url="https://stripe/x"))
    monkeypatch.setattr(pp, "is_configured", lambda: True)
    monkeypatch.setattr(pp, "create_order", lambda o, site: {"id": "PP1"})

    order = client.post("/api/orders/", json=_payload(published_article["id"])).json()
    oid, tok = order["id"], order["public_token"]

    assert client.post(f"/api/orders/{oid}/checkout").status_code == 422                 # senza token
    assert client.post(f"/api/orders/{oid}/checkout?token=sbagliato123").status_code == 404
    assert client.post(f"/api/orders/{oid}/checkout?token={tok}").json() == {"url": "https://stripe/x"}

    assert client.post(f"/api/paypal/orders/{oid}?token=sbagliato123").status_code == 404
    assert client.post(f"/api/paypal/orders/{oid}/capture?token=sbagliato123").status_code == 404
    assert client.post(f"/api/paypal/orders/{oid}?token={tok}").json() == {"id": "PP1"}


def test_unpaid_orders_expire_and_free_the_items(client, db_session, published_article):
    """Non pagato entro 2 ore (+ margine): l'ordine si annulla e il pezzo torna
    in vendita. Un pagamento Stripe arrivato dopo lo riprende se il pezzo e'
    ancora libero."""
    from datetime import datetime, timedelta, timezone
    from models.db import Article, Order, OrderStatus
    from helpers.reservation import scadi_non_pagati
    from api.stripe import _mark_paid

    oid = client.post("/api/orders/", json=_payload(published_article["id"])).json()["id"]
    assert scadi_non_pagati(db_session) == 0                       # appena creato: resta
    order = db_session.get(Order, oid)
    order.created_at = datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(hours=3)
    db_session.commit()
    assert scadi_non_pagati(db_session) == 1
    db_session.expire_all()
    assert db_session.get(Order, oid).status == OrderStatus.CANCELLED
    assert db_session.get(Article, published_article["id"]).reserved_order_id is None

    _mark_paid(db_session, oid, "pi_tardivo")                      # pagato in ritardo, pezzo libero
    db_session.expire_all()
    assert db_session.get(Order, oid).status == OrderStatus.PAID


def test_late_payment_on_a_resold_item_alerts_the_owner(client, db_session, published_article, monkeypatch):
    from datetime import datetime, timedelta, timezone
    from models.db import Order, OrderStatus
    from helpers.reservation import scadi_non_pagati
    from api.stripe import _mark_paid
    from utils import email as em
    inviate = []
    monkeypatch.setattr(em, "send_email", lambda **kw: inviate.append(kw) or True)

    primo = client.post("/api/orders/", json=_payload(published_article["id"])).json()["id"]
    db_session.get(Order, primo).created_at = datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(hours=3)
    db_session.commit()
    scadi_non_pagati(db_session)
    secondo = client.post("/api/orders/", json=_payload(published_article["id"], buyer_email="b@test.it")).json()["id"]
    assert secondo                                                   # il pezzo e' di nuovo in un ordine

    _mark_paid(db_session, primo, "pi_tardivo")
    db_session.expire_all()
    assert db_session.get(Order, primo).status == OrderStatus.CANCELLED
    assert any("Da rimborsare" in m["subject"] for m in inviate)


# --- carte in busta ---------------------------------------------------------


def _carta(client, admin_headers, admin_user, db_session, prezzo, titolo="Pikachu"):
    from models.db import Category
    carte = db_session.query(Category).filter(Category.slug == "carte").first()
    if carte is None:
        carte = Category(name="Carte", slug="carte")
        db_session.add(carte)
        db_session.commit()
    pokemon = db_session.query(Category).filter(Category.slug == "pokemon").first()
    if pokemon is None:
        pokemon = Category(name="Pokémon", slug="pokemon", parent_id=carte.id)
        db_session.add(pokemon)
        db_session.commit()
    return client.post("/api/articles/", headers=admin_headers, json={
        "user_id": admin_user.id, "title": titolo, "price": prezzo, "currency": "EUR",
        "condition": "USED", "status": "PUBLISHED", "quantity": 1, "category_id": pokemon.id,
    }).json()


def _busta(articoli, metodo, **extra):
    return {
        "buyer_name": "Mario Rossi", "buyer_email": "mario@test.it",
        "ship_street": "Via Roma 1", "ship_city": "Pisa", "ship_postal_code": "56100",
        "items": [{"article_id": a, "quantity": 1} for a in articoli],
        "adult_confirmed": True, "shipping_method": metodo, **extra,
    }


def test_cards_ship_in_an_envelope_at_home_even_with_the_locker_map(
        client, admin_headers, admin_user, db_session, monkeypatch):
    """Due carte da 3 €: busta non tracciata 1,50 €, tracciata 2,50 €, a
    casa anche con la mappa InPost attiva (in busta non c'e' locker)."""
    monkeypatch.setenv("INPOST_GEOWIDGET_TOKEN", "tok-test")
    a = _carta(client, admin_headers, admin_user, db_session, 3, "Pikachu")
    b = _carta(client, admin_headers, admin_user, db_session, 3, "Charmander")
    r = client.post("/api/orders/", json=_busta([a["id"], b["id"]], "busta"))
    assert r.status_code == 201, r.text
    o = r.json()
    assert (float(o["shipping_total"]), float(o["grand_total"]), o["shipping_method"]) == (1.5, 7.5, "busta")
    assert o["inpost_point_id"] is None and o["insured"] is False

    c = _carta(client, admin_headers, admin_user, db_session, 4, "Squirtle")
    r = client.post("/api/orders/", json=_busta([c["id"]], "busta_tracciata"))
    assert r.status_code == 201, r.text
    assert float(r.json()["shipping_total"]) == 2.5


def test_envelope_only_for_cards_within_the_limits(
        client, admin_headers, admin_user, db_session, published_article):
    """Non carte, oltre 20 € (non tracciata) o oltre 50 €: niente busta."""
    gioco = client.post("/api/orders/", json=_busta([published_article["id"]], "busta_tracciata"))
    assert gioco.status_code == 400 and "sole carte" in gioco.json()["detail"]

    cara = _carta(client, admin_headers, admin_user, db_session, 30, "Charizard")
    assert client.post("/api/orders/", json=_busta([cara["id"]], "busta")).status_code == 400
    r = client.post("/api/orders/", json=_busta([cara["id"]], "busta_tracciata"))
    assert r.status_code == 201 and float(r.json()["shipping_total"]) == 2.5
    # Oltre 50 € e oltre 20 carte: vedi test_envelope_rules (qui si
    # arriverebbe al limite di ordini per minuto)


def test_envelope_rules():
    from decimal import Decimal
    from helpers.shipping import metodi_disponibili
    assert metodi_disponibili(True, 2, Decimal("6")) == ["corriere", "busta_tracciata", "busta"]
    assert metodi_disponibili(True, 2, Decimal("25")) == ["corriere", "busta_tracciata"]
    assert metodi_disponibili(True, 21, Decimal("10")) == ["corriere"]
    assert metodi_disponibili(True, 1, Decimal("50.01")) == ["corriere"]
    assert metodi_disponibili(False, 1, Decimal("5")) == ["corriere"]


def test_an_order_with_23_items_goes_through(client, admin_headers, admin_user):
    """Un cliente con 23 carte del Team Rocket non riusciva a ordinare:
    il limite era 20 articoli. Ora 80 (sotto le 100 righe di Stripe)."""
    ids = [client.post("/api/articles/", headers=admin_headers, json={
        "user_id": admin_user.id, "title": f"Carta Team Rocket {i}", "price": 2, "currency": "EUR",
        "condition": "USED", "status": "PUBLISHED", "quantity": 1, "shipping_price": 1,
    }).json()["id"] for i in range(23)]
    r = client.post("/api/orders/", json=_payload(ids[0], items=[{"article_id": i, "quantity": 1} for i in ids]))
    assert r.status_code in (200, 201), r.text
    assert len(r.json()["items"]) == 23
    troppi = _payload(ids[0], items=[{"article_id": ids[0], "quantity": 1}] * 81)
    assert client.post("/api/orders/", json=troppi).status_code == 422


def test_a_new_attempt_replaces_the_buyers_own_unpaid_order(client, published_article):
    """PayPal chiuso o pagamento non riuscito: il nuovo tentativo dello
    stesso carrello annulla l'ordine vecchio, invece di trovare le carte
    prenotate da lui stesso (Carlo, 23 carte, carrello "vuoto")."""
    primo = client.post("/api/orders/", json=_payload(published_article["id"])).json()
    # Con il token sbagliato: bloccato (nessuno annulla l'ordine di un altro)
    sbagliato = {"id": primo["id"], "token": "x" * 32}
    assert client.post("/api/orders/", json=_payload(published_article["id"], sostituisce=sbagliato)).status_code == 409

    giusto = {"id": primo["id"], "token": primo["public_token"]}
    r = client.post("/api/orders/", json=_payload(published_article["id"], sostituisce=giusto))
    assert r.status_code in (200, 201), r.text
    assert r.json()["id"] != primo["id"]
    vecchio = client.get(f"/api/orders/{primo['id']}/status?token={primo['public_token']}").json()
    assert vecchio["cancelled"] is True


def test_buyer_sees_the_order_page_only_with_the_token(client, published_article):
    o = client.post("/api/orders/", json=_payload(published_article["id"])).json()
    r = client.get(f"/api/orders/{o['id']}/dettaglio?token={o['public_token']}")
    assert r.status_code == 200
    d = r.json()
    assert d["status"] == "PENDING" and d["items"][0]["title"] == "Game Boy Pocket" and d["ship_city"] == "Livorno"
    assert "buyer_email" not in d and "ship_street" not in d
    assert client.get(f"/api/orders/{o['id']}/dettaglio?token={'x' * 32}").status_code == 404
