"""Unit: quali job partono. In produzione DISABLE_SCHEDULER=1 (messo per
spegnere la sync Vinted) spegneva anche backup e controllo vendite: da
luglio niente backup. Ora la sync Vinted ha il suo interruttore."""
from utils import scheduler


def _avvia(monkeypatch, **env):
    for k in ("DISABLE_SCHEDULER", "DISABLE_VINTED_SYNC"):
        monkeypatch.delenv(k, raising=False)
    for k, v in env.items():
        monkeypatch.setenv(k, v)
    monkeypatch.setattr(scheduler, "_scheduler", None)
    scheduler.start_scheduler()
    try:
        return {j.id for j in scheduler._scheduler.get_jobs()} if scheduler._scheduler else set()
    finally:
        scheduler.stop_scheduler()


def test_without_vinted_the_other_jobs_still_run(monkeypatch):
    jobs = _avvia(monkeypatch, DISABLE_VINTED_SYNC="1")
    assert jobs == {"daily_backup", "marketplace_sales_sync", "weekly_price_watch", "italian_names",
                    "ebay_listings_watch", "weekly_newsletter", "weekly_andamento", "ebay_traffic",
                    "instagram_post_1230", "instagram_post_1830", "instagram_post_2100",
                    "instagram_stories", "instagram_stats", "instagram_report", "instagram_reel",
                    "instagram_token", "telegram_ripesca", "instagram_comments", "price_guide", "price_guide_match",
                    "cardtrader_link_products", "data_retention", "unpaid_orders_expiry", "channels_check",
                    "luca_monthly_sales", "incassi",
                    "sold_photos_cleanup", "packlink_tracking", "gift_card_programmate",
                    "instagram_domenica_proposta", "telegram_admin", "condizioni_misure"}


def test_everything_by_default(monkeypatch):
    assert "vinted_sync_hourly_check" in _avvia(monkeypatch)


def test_disable_scheduler_still_turns_everything_off(monkeypatch):
    assert _avvia(monkeypatch, DISABLE_SCHEDULER="1") == set()


def test_price_guide_update_is_paused(monkeypatch):
    """Fermato a mano: c'e' (si riaccende con GUIDA_PREZZI_IN_PAUSA = False)
    ma non ha una prossima esecuzione, neanche all'avvio."""
    for k in ("DISABLE_SCHEDULER", "DISABLE_VINTED_SYNC"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setattr(scheduler, "_scheduler", None)
    monkeypatch.setattr(scheduler, "_price_guide_da_rifare", lambda: True)
    scheduler.start_scheduler()
    try:
        assert scheduler._scheduler.get_job("price_guide").next_run_time is None
        assert scheduler._scheduler.get_job("price_guide_match").next_run_time is not None
    finally:
        scheduler.stop_scheduler()
