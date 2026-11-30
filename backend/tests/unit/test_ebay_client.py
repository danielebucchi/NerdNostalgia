"""Unit: config eBay + OAuth (consent URL, scambio code, cache access token)."""
import time

import pytest

from utils import ebay_client as eb


@pytest.fixture(autouse=True)
def _env(monkeypatch):
    monkeypatch.setenv("EBAY_ENV", "sandbox")
    monkeypatch.setenv("EBAY_MARKETPLACE_ID", "EBAY_IT")
    monkeypatch.setenv("EBAY_CLIENT_ID", "cid")
    monkeypatch.setenv("EBAY_CLIENT_SECRET", "sec")
    monkeypatch.setenv("EBAY_REDIRECT_RUNAME", "RuName-123")
    monkeypatch.delenv("EBAY_REFRESH_TOKEN", raising=False)
    eb._TOKENS.clear()
    yield


class _Resp:
    def __init__(self, status_code, payload):
        self.status_code = status_code
        self._payload = payload
        self.content = b"x"

    def json(self):
        return self._payload


def test_environment_urls():
    assert eb.is_sandbox() is True
    assert eb._api_base() == "https://api.sandbox.ebay.com"
    assert eb._auth_host() == "auth.sandbox.ebay.com"


def test_configured_flags():
    assert eb.can_start_consent() is True
    assert eb.is_configured() is False  # manca il refresh token
    import os
    os.environ["EBAY_REFRESH_TOKEN"] = "rt"
    try:
        assert eb.is_configured() is True
    finally:
        del os.environ["EBAY_REFRESH_TOKEN"]


def test_consent_url_contains_scopes_and_runame():
    url = eb.consent_url()
    assert url.startswith("https://auth.sandbox.ebay.com/oauth2/authorize?")
    assert "client_id=cid" in url
    assert "redirect_uri=RuName-123" in url
    assert "sell.inventory" in url


def test_exchange_code(monkeypatch):
    captured = {}

    def fake_post(url, headers=None, data=None, timeout=None):
        captured["url"] = url
        captured["data"] = data
        return _Resp(200, {"refresh_token": "RT", "refresh_token_expires_in": 47304000})

    monkeypatch.setattr(eb.requests, "post", fake_post)
    out = eb.exchange_code("the-code")
    assert out["refresh_token"] == "RT"
    assert captured["data"]["grant_type"] == "authorization_code"
    assert captured["data"]["code"] == "the-code"


def test_access_token_cached(monkeypatch):
    monkeypatch.setenv("EBAY_REFRESH_TOKEN", "rt")
    calls = {"n": 0}

    def fake_post(url, headers=None, data=None, timeout=None):
        calls["n"] += 1
        return _Resp(200, {"access_token": "AT%d" % calls["n"], "expires_in": 7200})

    monkeypatch.setattr(eb.requests, "post", fake_post)
    t1 = eb._access_token()
    t2 = eb._access_token()
    assert t1 == t2 == "AT1"
    assert calls["n"] == 1  # secondo giro dalla cache

    # scaduto → rinnova
    for t in eb._TOKENS.values():
        t["exp"] = time.time() - 1
    t3 = eb._access_token()
    assert t3 == "AT2"
    assert calls["n"] == 2


def test_a_500_on_a_repeatable_call_is_retried_once(monkeypatch):
    monkeypatch.setattr(eb, "_access_token", lambda scopes=None: "AT")
    monkeypatch.setattr(eb, "RIPROVA_DOPO", 0)
    risposte = [_Resp(500, {"errors": [{"errorId": 25001}]}), _Resp(200, {"ok": True})]
    chiamate = []

    def fake_request(method, url, **kw):
        chiamate.append(method)
        return risposte.pop(0)

    monkeypatch.setattr(eb.requests, "request", fake_request)
    assert eb._request("PUT", "/sell/inventory/v1/inventory_item/NN-PC-1", json={}) == {"ok": True}
    assert chiamate == ["PUT", "PUT"]


def test_a_500_on_publish_is_not_retried(monkeypatch):
    """Pubblicare due volte non e' innocuo: l'errore torna a chi chiama."""
    monkeypatch.setattr(eb, "_access_token", lambda scopes=None: "AT")
    monkeypatch.setattr(eb, "RIPROVA_DOPO", 0)
    chiamate = []

    def fake_request(method, url, **kw):
        chiamate.append(method)
        return _Resp(500, {"errors": []})

    monkeypatch.setattr(eb.requests, "request", fake_request)
    with pytest.raises(eb.EbayError):
        eb._request("POST", "/sell/inventory/v1/offer/1/publish")
    assert chiamate == ["POST"]


def test_new_consent_asks_for_promoted_listings_too():
    assert "sell.marketing" in eb.consent_url()


def _marketing_finto(monkeypatch, campagna=None, errore_ad=None):
    """eBay finto per la sponsorizzazione: registra le chiamate."""
    chiamate = []
    stato = {"campagna": campagna}

    def request(method, path, *, params=None, json=None, extra_headers=None, scopes=None):
        assert scopes and eb.MARKETING_SCOPE in scopes
        chiamate.append((method, path, json))
        if path.endswith("get_campaign_by_name"):
            if stato["campagna"] is None:
                raise eb.EbayError("non c'e'", 404)
            return stato["campagna"]
        if path == "/sell/marketing/v1/ad_campaign":
            stato["campagna"] = {"campaignId": "C9", "campaignStatus": "RUNNING"}
            return None
        if errore_ad:
            raise errore_ad
        return {"adId": "A1"}

    monkeypatch.setattr(eb, "_request", request)
    return chiamate


def test_listing_is_promoted_at_two_percent_creating_the_campaign_once(monkeypatch):
    chiamate = _marketing_finto(monkeypatch)
    assert eb.promuovi("123") is True
    crea = [c for c in chiamate if c[1] == "/sell/marketing/v1/ad_campaign"]
    assert crea[0][2]["fundingStrategy"] == {"fundingModel": "COST_PER_SALE", "bidPercentage": "2.0"}
    assert chiamate[-1] == ("POST", "/sell/marketing/v1/ad_campaign/C9/ad",
                            {"listingId": "123", "bidPercentage": "2.0"})


def test_existing_campaign_is_reused(monkeypatch):
    chiamate = _marketing_finto(monkeypatch, {"campaignId": "C1", "campaignStatus": "RUNNING"})
    assert eb.promuovi("123") is True
    assert not [c for c in chiamate if c[1] == "/sell/marketing/v1/ad_campaign"]
    assert chiamate[-1][1] == "/sell/marketing/v1/ad_campaign/C1/ad"


def test_promotion_failure_never_blocks_publishing(monkeypatch):
    _marketing_finto(monkeypatch, {"campaignId": "C1", "campaignStatus": "RUNNING"},
                     errore_ad=eb.EbayError("scope", 403, {"errors": [{"message": "Insufficient permissions"}]}))
    assert eb.promuovi("123") is False
    _marketing_finto(monkeypatch, {"campaignId": "C1", "campaignStatus": "RUNNING"},
                     errore_ad=eb.EbayError("gia' dentro", 409))
    assert eb.promuovi("123") is True
