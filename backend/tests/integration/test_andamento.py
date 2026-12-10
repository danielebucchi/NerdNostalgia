"""Integration: andamento del negozio (vendite per settimana, consigli)."""
from datetime import datetime, timedelta

from models.db import Article, ArticleCondition, ArticleStatus
from models.db.articles import VintedStatus

OGGI = datetime(2026, 12, 10, 12, 0)  # giovedi'


def _art(db_session, admin_user, **kw):
    dati = dict(user_id=admin_user.id, title="Pezzo", price=10, condition=ArticleCondition.USED,
                status=ArticleStatus.PUBLISHED, images=["https://x/1.webp", "https://x/2.webp", "https://x/3.webp"])
    a = Article(**{**dati, **kw})
    db_session.add(a)
    db_session.commit()
    return a


def test_sales_per_week_and_channel(db_session, admin_user):
    from utils import andamento
    lunedi_scorso = datetime(2026, 11, 30, 10, 0)
    for i in range(3):
        _art(db_session, admin_user, status=ArticleStatus.SOLD, vinted_status=VintedStatus.SOLD, vinted_price=12,
             sold_at=lunedi_scorso + timedelta(days=i), published_at=lunedi_scorso - timedelta(days=10))
    _art(db_session, admin_user, status=ArticleStatus.SOLD, sold_at=OGGI - timedelta(days=1))

    r = andamento.riepilogo(db_session, settimane=4, oggi=OGGI)
    scorsa = r["settimana_scorsa"]
    assert scorsa["settimana"] == "2026-11-30" and scorsa["totale"] == 3
    assert scorsa["per_canale"]["vinted"] == 3 and scorsa["incasso"] == 36.0
    assert r["questa_settimana"]["per_canale"]["altro"] == 1
    assert r["ultime_8_settimane"]["quota_vinted"] == 75


def test_advice_points_at_the_right_articles(db_session, admin_user):
    from utils import andamento
    vecchio = _art(db_session, admin_user, title="Fermo su Vinted", vinted_status=VintedStatus.LISTED,
                   vinted_url="https://www.vinted.it/items/1", published_at=OGGI - timedelta(days=45))
    _art(db_session, admin_user, title="Nuovo su Vinted", vinted_status=VintedStatus.LISTED,
         published_at=OGGI - timedelta(days=3))
    fermo = _art(db_session, admin_user, title="Da mesi", price=20, published_at=OGGI - timedelta(days=120))
    _art(db_session, admin_user, title="Una foto", images=["https://x/1.webp"], published_at=OGGI)
    # La maggior parte delle vendite viene da Vinted
    for i in range(3):
        _art(db_session, admin_user, status=ArticleStatus.SOLD, vinted_status=VintedStatus.SOLD,
             sold_at=OGGI - timedelta(days=i + 1))

    consigli = {c["tipo"]: c for c in andamento.riepilogo(db_session, oggi=OGGI)["consigli"]}
    assert [a["titolo"] for a in consigli["rinnova_vinted"]["articoli"]] == ["Fermo su Vinted"]
    assert consigli["rinnova_vinted"]["articoli"][0]["link"] == vecchio.vinted_url
    ribasso = consigli["ribasso"]["articoli"]
    assert ribasso[0]["article_id"] == fermo.id and ribasso[0]["prezzo_proposto"] == 18.0
    assert "Da mesi" in [a["titolo"] for a in consigli["metti_su_vinted"]["articoli"]]
    assert [a["titolo"] for a in consigli["poche_foto"]["articoli"]] == ["Una foto"]


def test_weekly_summary_goes_by_email_and_ntfy(db_session, admin_user, monkeypatch):
    from utils import andamento, email as em, notify
    inviate, notifiche = [], []
    monkeypatch.setattr(em, "send_email", lambda **kw: inviate.append(kw) or True)
    monkeypatch.setattr(notify, "invia", lambda *a, **kw: notifiche.append(a) or True)
    _art(db_session, admin_user, status=ArticleStatus.SOLD, vinted_status=VintedStatus.SOLD,
         sold_at=datetime.now() - timedelta(days=7))
    andamento.invia_settimanale(db_session)
    assert inviate and "Consigli" in inviate[0]["text_body"] and "/admin/andamento" in inviate[0]["text_body"]
    assert notifiche and notifiche[0][0] == "Andamento della settimana"


def test_api_is_admin_only(client, admin_headers):
    assert client.get("/api/andamento").status_code in (401, 403)
    r = client.get("/api/andamento", headers=admin_headers)
    assert r.status_code == 200 and "consigli" in r.json()


def test_favourites_drive_offers_and_renewals(db_session, admin_user):
    from utils import andamento

    def su_vinted(titolo, giorni, n=None, storia=None):
        meta = {"vinted_preferiti": {"n": n, "storia": storia or {}}} if n is not None else {}
        return _art(db_session, admin_user, title=titolo, vinted_status=VintedStatus.LISTED,
                    vinted_url=f"https://www.vinted.it/items/{titolo}", published_at=OGGI - timedelta(days=giorni),
                    article_metadata=meta)

    su_vinted("Piace", 20, n=5, storia={"2026-12-01": 2, "2026-12-10": 5})
    su_vinted("Piace ma nuovo", 5, n=8)
    su_vinted("Uno salvato", 60, n=1)
    su_vinted("Nessuno", 40, n=0)
    su_vinted("Mai letto", 50)

    r = andamento.riepilogo(db_session, oggi=OGGI)
    consigli = {c["tipo"]: c for c in r["consigli"]}
    offerta = consigli["offerta_preferiti"]["articoli"]
    assert [a["titolo"] for a in offerta] == ["Piace"] and offerta[0]["preferiti"] == 5
    # Prima chi non ha nessun preferito, poi per eta'
    assert [a["titolo"] for a in consigli["rinnova_vinted"]["articoli"]] == ["Nessuno", "Uno salvato", "Mai letto"]
    assert "0 nei preferiti" in consigli["rinnova_vinted"]["articoli"][0]["testo"]
    iv = r["in_vendita"]
    assert iv["preferiti_vinted"] == 14 and iv["preferiti_vinted_7_giorni"] == 3  # senza storico non si sa quando sono arrivati
    assert iv["senza_preferiti_vinted"] == 1
