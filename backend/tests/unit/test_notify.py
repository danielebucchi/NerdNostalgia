"""Unit: notifiche ntfy, e l'avviso quando un annuncio va tolto da Vinted."""
from models.db import Article


def test_without_configuration_nothing_is_sent(monkeypatch):
    from utils import notify
    monkeypatch.delenv("NTFY_URL", raising=False)
    chiamate = []
    monkeypatch.setattr(notify.requests, "post", lambda *a, **kw: chiamate.append(a))
    assert notify.invia("t", "x") is False and chiamate == []


def test_vinted_to_remove_sends_one_notification(monkeypatch):
    from utils import notify, vinted_da_togliere
    monkeypatch.setenv("NTFY_URL", "https://ntfy.example.test")
    monkeypatch.setenv("NTFY_TOPIC", "nerdnostalgia")
    monkeypatch.setenv("NTFY_USER", "server")
    monkeypatch.setenv("NTFY_PASSWORD", "pw")
    inviate = []

    class _R:
        status_code = 200
        text = ""

    def post(url, data=None, headers=None, auth=None, timeout=None):
        inviate.append((url, data.decode(), headers, auth))
        return _R()

    monkeypatch.setattr(notify.requests, "post", post)
    art = Article(title="Magneton set base 9", vinted_url="https://www.vinted.it/items/1", article_metadata={})
    vinted_da_togliere.segna(art)
    vinted_da_togliere.segna(art)  # gia' segnato: niente seconda notifica
    assert len(inviate) == 1
    url, testo, headers, auth = inviate[0]
    assert url == "https://ntfy.example.test/nerdnostalgia" and "Magneton" in testo
    assert headers["Click"] == "https://www.vinted.it/items/1" and auth == ("server", "pw")
