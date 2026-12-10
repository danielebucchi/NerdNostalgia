"""Integration: visite e impressioni eBay (Analytics) negli articoli e nei consigli."""
from datetime import date, datetime, timedelta

from models.db import Article, ArticleCondition, ArticleStatus
from utils import ebay_client as eb


def _su_ebay(db_session, admin_user, listing, giorni=60, **kw):
    a = Article(user_id=admin_user.id, title=f"Su eBay {listing}", price=10, condition=ArticleCondition.USED,
                status=ArticleStatus.PUBLISHED, ebay_listing_id=listing, ebay_url=f"https://www.ebay.it/itm/{listing}",
                images=["a", "b", "c"], published_at=datetime(2026, 12, 10) - timedelta(days=giorni), **kw)
    db_session.add(a)
    db_session.commit()
    return a


def test_report_is_parsed_by_metric_name(monkeypatch):
    chiamate = []

    def finto(method, path, **kw):
        chiamate.append(kw["params"])
        return {"header": {"metrics": [{"key": "LISTING_IMPRESSION_TOTAL"}, {"key": "LISTING_VIEWS_TOTAL"}]},
                "records": [{"dimensionValues": [{"value": "111"}],
                             "metricValues": [{"value": 500, "applicable": True}, {"value": 20}]}]}
    monkeypatch.setattr(eb, "_request", finto)
    assert eb.traffico(["111", "222", "111"], "20261110", "20261209") == {"111": {"viste": 20, "impressioni": 500}}
    f = chiamate[0]["filter"]
    assert "date_range:[20261110..20261209]" in f and "listing_ids:{111|222}" in f


def test_nightly_job_stores_traffic_and_advice_uses_it(db_session, admin_user, monkeypatch):
    from utils import andamento, ebay_traffico
    guardato = _su_ebay(db_session, admin_user, "111")
    _su_ebay(db_session, admin_user, "222")
    _su_ebay(db_session, admin_user, "333", giorni=5)  # troppo nuovo per giudicarlo
    monkeypatch.setattr(eb, "is_configured", lambda: True)
    monkeypatch.setattr(eb, "traffico", lambda ids, dal, al: {
        "111": {"viste": 40, "impressioni": 900}, "333": {"viste": 0, "impressioni": 2}})

    assert ebay_traffico.aggiorna(db_session, oggi=date(2026, 12, 10))["aggiornati"] == 3
    db_session.expire_all()
    assert guardato.article_metadata["ebay_traffico"] == {"viste": 40, "impressioni": 900, "letto": "2026-12-10"}

    r = andamento.riepilogo(db_session, oggi=datetime(2026, 12, 10, 12))
    consigli = {c["tipo"]: c for c in r["consigli"]}
    assert [a["titolo"] for a in consigli["ebay_visto_non_comprato"]["articoli"]] == ["Su eBay 111"]
    # Non comparso nel report = zero impressioni
    assert [a["titolo"] for a in consigli["ebay_invisibile"]["articoli"]] == ["Su eBay 222"]
    assert r["in_vendita"]["ebay_viste_30_giorni"] == 40
    assert not any("eBay" in m for m in r["mancano"])


def test_without_analytics_consent_it_skips(db_session, admin_user, monkeypatch):
    from utils import andamento, ebay_traffico
    _su_ebay(db_session, admin_user, "111")
    monkeypatch.setattr(eb, "is_configured", lambda: True)

    def senza_scope(*a, **kw):
        raise eb.EbayError("Refresh token fallito (400)", 400, {"error": "invalid_scope"})
    monkeypatch.setattr(eb, "traffico", senza_scope)
    assert ebay_traffico.aggiorna(db_session)["saltato"]
    assert any("consenso eBay" in m for m in andamento.riepilogo(db_session)["mancano"])


def test_refresh_now_is_admin_only(client, admin_headers, monkeypatch):
    monkeypatch.setattr(eb, "is_configured", lambda: False)
    assert client.post("/api/andamento/ebay-traffico").status_code in (401, 403)
    assert client.post("/api/andamento/ebay-traffico", headers=admin_headers).json()["aggiornati"] == 0
