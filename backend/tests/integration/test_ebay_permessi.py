"""Lo stato eBay dice quali permessi il consenso non copre."""
from utils import ebay_client as eb


def test_status_elenca_i_permessi_mancanti(client, admin_headers, monkeypatch):
    monkeypatch.setenv("EBAY_CLIENT_ID", "id")
    monkeypatch.setenv("EBAY_CLIENT_SECRET", "s")
    monkeypatch.setenv("EBAY_REFRESH_TOKEN", "r")

    def token(scopes=None):
        if scopes and eb.ANALYTICS_SCOPE in scopes:
            raise eb.EbayError("Refresh token fallito (400)", 400, {"error": "invalid_scope"})
        return "t"
    monkeypatch.setattr(eb, "_access_token", token)
    stato = client.get("/api/ebay/status", headers=admin_headers).json()
    assert stato["configured"] is True
    assert stato["permessi_mancanti"] == ["visite e traffico delle inserzioni (analytics)"]
