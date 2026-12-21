"""
APScheduler wrapper: pianifica un singolo job 'vinted_sync' che gira
ogni giorno all'ora configurata in vinted_settings.sync_hour.

Filosofia: il job ricarica le settings ad ogni run, cosi' una modifica
di sync_hour avra effetto al prossimo tick (entro 1h) senza riavvio.
"""
from __future__ import annotations

import logging
import os
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.cron import CronTrigger
from apscheduler.triggers.interval import IntervalTrigger

from models.db import VintedSettings
from utils.backup import run_backup
from utils.session import SessionLocal
from utils.vinted_sync import run_sync

LOGGER = logging.getLogger("scheduler")

APP_TZ_NAME = os.getenv("APP_TIMEZONE", "Europe/Rome")
APP_TZ = ZoneInfo(APP_TZ_NAME)

_scheduler: BackgroundScheduler | None = None


def _vinted_job():
    """Eseguito ogni ora: controlla se l'hour corrente coincide con sync_hour."""
    db = SessionLocal()
    try:
        settings = db.query(VintedSettings).order_by(VintedSettings.id.asc()).first()
        if settings is None or not settings.enabled:
            return
        now_local = datetime.now(tz=APP_TZ)
        if now_local.hour != settings.sync_hour:
            return
        if settings.last_run_at and settings.last_run_at.date() == now_local.date():
            return
        LOGGER.info("Cron Vinted sync triggered at hour %d (%s)", now_local.hour, APP_TZ_NAME)
        run_sync(db, triggered_by="cron")
    except Exception as exc:  # noqa: BLE001
        LOGGER.exception("Cron Vinted job error: %s", exc)
    finally:
        db.close()


def _sales_job():
    """Vendite su CardTrader/eBay: la carta si ritira dagli altri canali."""
    from utils import sales_sync
    db = SessionLocal()
    try:
        esito = sales_sync.run(db)
        if esito["vendute"]:
            LOGGER.info("Vendite fuori dal sito: %s", esito["vendute"])
    except Exception as exc:  # noqa: BLE001
        LOGGER.exception("Controllo vendite fallito: %s", exc)
    finally:
        db.close()


def _controllo_canali_job():
    """Notte: sito, CardTrader ed eBay come la collezione (utils/controllo_canali)."""
    from utils import controllo_canali
    db = SessionLocal()
    try:
        controllo_canali.run(db)
    except Exception as exc:  # noqa: BLE001
        LOGGER.exception("Controllo canali fallito: %s", exc)
    finally:
        db.close()


def _andamento_job():
    """Lunedi' mattina: riepilogo della settimana e consigli (email + ntfy)."""
    from utils import andamento
    db = SessionLocal()
    try:
        andamento.invia_settimanale(db)
    except Exception as exc:  # noqa: BLE001
        LOGGER.exception("Riepilogo settimanale fallito: %s", exc)
    finally:
        db.close()


def _vendite_luca_job():
    """Il primo del mese: le carte di Luca vendute nel mese prima, per email."""
    from utils import vendite_luca
    db = SessionLocal()
    try:
        vendite_luca.invia(db)
    except Exception as exc:  # noqa: BLE001
        LOGGER.exception("Email delle vendite di Luca non inviata: %s", exc)
    finally:
        db.close()


def _incassi_job():
    """Ogni ora: le vendite nuove fra gli incassi, e gli accrediti CardTrader."""
    from utils import incassi
    db = SessionLocal()
    try:
        incassi.run(db)
    except Exception as exc:  # noqa: BLE001
        LOGGER.exception("Incassi non aggiornati: %s", exc)
    finally:
        db.close()


def _packlink_job():
    """Ogni 20 minuti: le etichette pagate su Packlink → ordine spedito."""
    from utils import packlink
    db = SessionLocal()
    try:
        packlink.aggiorna_spedizioni(db)
    except Exception as exc:  # noqa: BLE001
        LOGGER.warning("Spedizioni Packlink non lette: %s", exc)
    finally:
        db.close()


def _ebay_traffico_job():
    """Ogni notte: visite e impressioni delle inserzioni eBay (ultimi 30 giorni)."""
    from utils import ebay_traffico
    db = SessionLocal()
    try:
        LOGGER.info("Traffico eBay: %s", ebay_traffico.aggiorna(db))
    except Exception as exc:  # noqa: BLE001
        LOGGER.exception("Traffico eBay fallito: %s", exc)
    finally:
        db.close()


def _ebay_watch_job():
    """Inserzioni eBay chiuse o nascoste da eBay: email."""
    from utils import ebay_watch
    db = SessionLocal()
    try:
        esito = ebay_watch.run(db)
        if esito["sparite"]:
            LOGGER.info("Inserzioni eBay non piu' attive: %s", esito["sparite"])
    except Exception as exc:  # noqa: BLE001
        LOGGER.exception("Controllo inserzioni eBay fallito: %s", exc)
    finally:
        db.close()


def _price_watch_job():
    """Rivalutazione settimanale: segnala i prezzi lontani dal mercato."""
    from utils import price_watch
    db = SessionLocal()
    try:
        price_watch.run(db)
    except Exception as exc:  # noqa: BLE001
        LOGGER.exception("Rivalutazione settimanale fallita: %s", exc)
    finally:
        db.close()


def _newsletter_job():
    """Venerdi' alle 18: nuovi arrivi ai clienti con consenso (se accesa)."""
    from utils import newsletter
    db = SessionLocal()
    try:
        esito = newsletter.run_settimanale(db)
        if esito:
            LOGGER.info("Newsletter: %s", esito)
    except Exception as exc:  # noqa: BLE001
        LOGGER.exception("Newsletter fallita: %s", exc)
    finally:
        db.close()


def _instagram_carousel_job(slot: str):
    """Ogni fascia oraria: il post del giorno e la rubrica, ciascuno solo se
    e' la sua fascia di oggi."""
    from utils import instagram, instagram_rubriche
    db = SessionLocal()
    try:
        instagram.post_del_giorno(db, slot)
    except Exception as exc:  # noqa: BLE001
        LOGGER.exception("Instagram, carosello fallito: %s", exc)
        db.rollback()
    try:
        instagram_rubriche.rubrica_del_giorno(db, slot)
    except Exception as exc:  # noqa: BLE001
        LOGGER.exception("Instagram, rubrica fallita: %s", exc)
    finally:
        db.close()


def _instagram_comments_job():
    from utils import instagram_rubriche
    db = SessionLocal()
    try:
        instagram_rubriche.rispondi_ai_commenti(db)
    except Exception as exc:  # noqa: BLE001
        LOGGER.warning("Instagram, risposte ai commenti non mandate: %s", exc)
    finally:
        db.close()


def _instagram_stats_job():
    from utils import instagram, instagram_stats
    db = SessionLocal()
    try:
        if instagram.acceso(db):
            instagram_stats.importa_storico(db)
            instagram_stats.aggiorna(db)
    except Exception as exc:  # noqa: BLE001
        LOGGER.warning("Instagram, statistiche non lette: %s", exc)
    finally:
        db.close()


def _instagram_report_job():
    from utils import instagram, instagram_stats
    db = SessionLocal()
    try:
        if instagram.acceso(db):
            instagram_stats.manda_report(db)
    except Exception as exc:  # noqa: BLE001
        LOGGER.exception("Instagram, report fallito: %s", exc)
    finally:
        db.close()


def _instagram_reel_job():
    from utils import instagram_reel
    db = SessionLocal()
    try:
        instagram_reel.pubblica(db)
    except Exception as exc:  # noqa: BLE001
        LOGGER.exception("Instagram, Reel del mese fallito: %s", exc)
    finally:
        db.close()


def _instagram_stories_job():
    from utils import instagram
    db = SessionLocal()
    try:
        instagram.pubblica_storie(db)
    except Exception as exc:  # noqa: BLE001
        LOGGER.exception("Instagram, Storie fallite: %s", exc)
    finally:
        db.close()


def _instagram_token_job():
    from utils import instagram
    db = SessionLocal()
    try:
        instagram.rinnova_token(db)
    except Exception as exc:  # noqa: BLE001
        LOGGER.exception("Instagram, rinnovo token fallito: %s", exc)
    finally:
        db.close()


def _telegram_ripesca_job():
    from utils import telegram_channel
    db = SessionLocal()
    try:
        telegram_channel.ripesca(db)
    except Exception as exc:  # noqa: BLE001
        LOGGER.exception("Telegram, ripescaggio fallito: %s", exc)
    finally:
        db.close()


# Aggiornamento settimanale della guida prezzi fermato da Daniele
# (dicembre 2026): False per riaccenderlo.
GUIDA_PREZZI_IN_PAUSA = True


def _price_guide_job():
    from utils import price_guide
    db = SessionLocal()
    try:
        price_guide.aggiorna(db)
    except Exception as exc:  # noqa: BLE001
        LOGGER.exception("Guida prezzi non aggiornata: %s", exc)
    finally:
        db.close()


def _price_guide_abbina_job():
    from utils import price_guide
    db = SessionLocal()
    try:
        price_guide.abbina_articoli(db)
    except Exception as exc:  # noqa: BLE001
        LOGGER.warning("Guida prezzi, abbinamento articoli fallito: %s", exc)
    try:
        from utils import abbina_yugioh
        abbina_yugioh.abbina_articoli(db)
    except Exception as exc:  # noqa: BLE001
        db.rollback()
        LOGGER.warning("Yu-Gi-Oh!, abbinamento articoli fallito: %s", exc)
    finally:
        db.close()


def _ordini_scaduti_job():
    from helpers.reservation import scadi_non_pagati
    db = SessionLocal()
    try:
        scadi_non_pagati(db)
    except Exception as exc:  # noqa: BLE001
        LOGGER.warning("Annullamento ordini non pagati fallito: %s", exc)
    finally:
        db.close()


def _foto_vendute_job():
    """Ogni notte: via le foto degli articoli venduti da piu' di 90 giorni."""
    from utils import foto_vendute
    db = SessionLocal()
    try:
        foto_vendute.esegui(db)
    except Exception as exc:  # noqa: BLE001
        LOGGER.warning("Foto dei venduti non pulite: %s", exc)
    finally:
        db.close()


def _gift_card_job():
    """Ogni mattina: le gift card da mandare oggi."""
    from utils import gift_card
    db = SessionLocal()
    try:
        gift_card.invia_programmate(db)
    except Exception as exc:  # noqa: BLE001
        LOGGER.warning("Gift card programmate non inviate: %s", exc)
    finally:
        db.close()


def _domenica_proposta_job():
    """Il sabato: la notizia della domenica, in privato su Telegram."""
    from utils import instagram, instagram_domenica
    db = SessionLocal()
    try:
        if instagram.acceso(db):
            instagram_domenica.proponi(db)
    except Exception as exc:  # noqa: BLE001
        LOGGER.warning("Notizia della domenica non proposta: %s", exc)
    finally:
        db.close()


def _telegram_admin_job():
    """Ogni due minuti: i tasti premuti nei messaggi privati del bot."""
    from utils import instagram_domenica, telegram_admin  # noqa: F401 — registra i gestori dei tasti
    db = SessionLocal()
    try:
        telegram_admin.leggi_risposte(db)
    except Exception as exc:  # noqa: BLE001
        LOGGER.warning("Risposte Telegram non lette: %s", exc)
    finally:
        db.close()


def _condizioni_job():
    """Ogni notte: le misure di usura delle carte nuove (o riscansionate)."""
    from utils import condizione_misure
    db = SessionLocal()
    try:
        condizione_misure.aggiorna(db, limite=500)
    except Exception as exc:  # noqa: BLE001
        LOGGER.warning("Misure delle condizioni non aggiornate: %s", exc)
    finally:
        db.close()


def _pulizia_dati_job():
    from utils import pulizia
    db = SessionLocal()
    try:
        pulizia.esegui(db)
    except Exception as exc:  # noqa: BLE001
        LOGGER.warning("Pulizia dati non riuscita: %s", exc)
    finally:
        db.close()


def _cardtrader_collega_job():
    from utils import cardtrader_client, cardtrader_sync
    if not cardtrader_client.is_configured():
        return
    db = SessionLocal()
    try:
        cardtrader_sync.collega_prodotti(db)
    except Exception as exc:  # noqa: BLE001
        LOGGER.warning("CardTrader, collegamento prodotti fallito: %s", exc)
    finally:
        db.close()


def _price_guide_da_rifare() -> bool:
    from utils import price_guide
    db = SessionLocal()
    try:
        return price_guide.da_rifare(db)
    except Exception:  # noqa: BLE001 — tabella non ancora creata
        return False
    finally:
        db.close()


def _italian_names_job():
    """Nomi italiani alle carte che non li hanno (e titoli del sito)."""
    from utils.card_listing import aggiorna_nomi_italiani
    db = SessionLocal()
    try:
        aggiorna_nomi_italiani(db)
    except Exception as exc:  # noqa: BLE001
        LOGGER.exception("Nomi italiani: %s", exc)
    finally:
        db.close()


def start_scheduler() -> None:
    """Avvia lo scheduler in background.

    DISABLE_SCHEDULER=1 spegne tutto (test, sviluppo).
    DISABLE_VINTED_SYNC=1 spegne solo la sync Vinted: in produzione Vinted
    blocca l'IP del server (Cloudflare) e la sync gira dal Mac. Prima per
    questo si usava DISABLE_SCHEDULER, che pero' spegneva anche backup,
    controllo vendite e rivalutazione: da luglio non si facevano backup."""
    global _scheduler
    if os.getenv("DISABLE_SCHEDULER") == "1":
        LOGGER.info("Scheduler disabilitato da env DISABLE_SCHEDULER=1")
        return
    # Un job che fallisce manda un'email al titolare (utils/avvisi_job.py).
    from utils import avvisi_job
    avvisi_job.attiva()
    if _scheduler is not None:
        return
    _scheduler = BackgroundScheduler(timezone=APP_TZ)
    if os.getenv("DISABLE_VINTED_SYNC") == "1":
        LOGGER.info("Sync Vinted dal server spenta (DISABLE_VINTED_SYNC=1): gira dal Mac")
    else:
        # Job orario che decide internamente se eseguire (basato su sync_hour)
        _scheduler.add_job(
            _vinted_job,
            CronTrigger(minute=5),
            id="vinted_sync_hourly_check",
            replace_existing=True,
        )
    # Vendite su CardTrader/eBay ogni 15 minuti: una carta venduta li' non
    # deve restare in vendita sul sito e sull'altro marketplace.
    _scheduler.add_job(
        _sales_job,
        CronTrigger(minute="*/15"),
        id="marketplace_sales_sync",
        replace_existing=True,
        max_instances=1,
        coalesce=True,
    )
    # Alle 5:10, quando non si scansiona e non si vende: le inserzioni sono
    # davvero come la collezione? Corregge le quantita' e i prodotti spariti,
    # segnala il resto (email + ntfy, solo se c'e' qualcosa).
    _scheduler.add_job(
        _controllo_canali_job,
        CronTrigger(hour=5, minute=10),
        id="channels_check",
        replace_existing=True,
        max_instances=1,
        coalesce=True,
    )
    # Lunedi' alle 8:30: come e' andata la settimana, e cosa fare.
    _scheduler.add_job(
        _andamento_job,
        CronTrigger(day_of_week="mon", hour=8, minute=30),
        id="weekly_andamento",
        replace_existing=True,
        max_instances=1,
        coalesce=True,
    )
    # Alle 3:00, prima del backup delle 3:30: le foto dei venduti da piu'
    # di 90 giorni non finiscono piu' negli archivi.
    _scheduler.add_job(
        _foto_vendute_job,
        CronTrigger(hour=3, minute=0),
        id="sold_photos_cleanup",
        replace_existing=True,
        max_instances=1,
        coalesce=True,
    )
    # Alle 2:40: le misure di usura delle carte nuove (Controllo condizioni).
    _scheduler.add_job(
        _condizioni_job,
        CronTrigger(hour=2, minute=40),
        id="condizioni_misure",
        replace_existing=True,
        max_instances=1,
        coalesce=True,
    )
    # Alle 8:00: le gift card col giorno d'invio arrivato.
    _scheduler.add_job(
        _gift_card_job,
        CronTrigger(hour=8, minute=0),
        id="gift_card_programmate",
        replace_existing=True,
        max_instances=1,
        coalesce=True,
    )
    # Ogni 20 minuti: tracciamento delle bozze Packlink (spento senza chiave).
    _scheduler.add_job(
        _packlink_job,
        CronTrigger(minute="*/20"),
        id="packlink_tracking",
        replace_existing=True,
        max_instances=1,
        coalesce=True,
    )
    # Ogni ora: incassi (vendite nuove, accrediti CardTrader).
    _scheduler.add_job(
        _incassi_job,
        CronTrigger(minute=50),
        id="incassi",
        replace_existing=True,
        max_instances=1,
        coalesce=True,
    )
    # Il primo del mese alle 8:00: le carte di Luca vendute nel mese prima.
    _scheduler.add_job(
        _vendite_luca_job,
        CronTrigger(day=1, hour=8, minute=0),
        id="luca_monthly_sales",
        replace_existing=True,
        max_instances=1,
        coalesce=True,
    )
    _scheduler.add_job(
        _ebay_traffico_job,
        CronTrigger(hour=6, minute=20),
        id="ebay_traffic",
        replace_existing=True,
        max_instances=1,
        coalesce=True,
    )
    # Ogni ora: inserzioni eBay che eBay ha chiuso o nascosto (es. per una
    # regola) mentre la carta o l'articolo risultano in vendita.
    _scheduler.add_job(
        _ebay_watch_job,
        CronTrigger(minute=40),
        id="ebay_listings_watch",
        replace_existing=True,
        max_instances=1,
        coalesce=True,
    )
    # Lunedi' alle 04:15: rivaluta le carte in vendita e segnala per email
    # quelle il cui prezzo di mercato si e' spostato (i prezzi non li tocca).
    _scheduler.add_job(
        _price_watch_job,
        CronTrigger(day_of_week="mon", hour=4, minute=15),
        id="weekly_price_watch",
        replace_existing=True,
        max_instances=1,
        coalesce=True,
    )
    # Nomi italiani: poco dopo l'avvio (cosi' un deploy sistema le carte che
    # ne erano senza) e poi ogni notte alle 04:45 per le nuove.
    _scheduler.add_job(
        _italian_names_job,
        CronTrigger(hour=4, minute=45),
        id="italian_names",
        replace_existing=True,
        max_instances=1,
        coalesce=True,
        next_run_time=datetime.now(tz=APP_TZ) + timedelta(minutes=2),
    )
    # Newsletter dei nuovi arrivi: venerdi' 18:00, parte solo se accesa in
    # Impostazioni (newsletter_enabled).
    _scheduler.add_job(
        _newsletter_job,
        CronTrigger(day_of_week="fri", hour=18, minute=0),
        id="weekly_newsletter",
        replace_existing=True,
        max_instances=1,
        coalesce=True,
    )
    # Instagram (parte solo se acceso in Impostazioni): il post del giorno
    # in una delle fasce orarie, quella che le statistiche dicono raggiunga
    # piu' persone (instagram_stats.slot_di_oggi); le Storie dei pezzi sopra
    # soglia ogni mezz'ora di giorno; le statistiche ogni due ore (quelle
    # delle Storie Instagram le tiene solo 24 ore); il report il lunedi'
    # mattina; il Reel dei venduti il primo del mese; il rinnovo del token
    # il lunedi' alle 05:00.
    from utils.instagram_stats import SLOT
    for slot in SLOT:
        ora, minuto = slot.split(":")
        _scheduler.add_job(
            _instagram_carousel_job,
            CronTrigger(hour=int(ora), minute=int(minuto)),
            args=[slot],
            id=f"instagram_post_{ora}{minuto}",
            replace_existing=True,
            max_instances=1,
            coalesce=True,
        )
    # Sabato alle 17: la notizia della domenica da approvare su Telegram; i
    # tasti si leggono ogni due minuti.
    _scheduler.add_job(
        _domenica_proposta_job,
        CronTrigger(day_of_week="sat", hour=17, minute=0),
        id="instagram_domenica_proposta",
        replace_existing=True,
        max_instances=1,
        coalesce=True,
    )
    _scheduler.add_job(
        _telegram_admin_job,
        CronTrigger(minute="*/2"),
        id="telegram_admin",
        replace_existing=True,
        max_instances=1,
        coalesce=True,
    )
    _scheduler.add_job(
        _instagram_comments_job,
        CronTrigger(minute="*/10"),
        id="instagram_comments",
        replace_existing=True,
        max_instances=1,
        coalesce=True,
    )
    _scheduler.add_job(
        _instagram_stats_job,
        CronTrigger(hour="*/2", minute=50),
        id="instagram_stats",
        replace_existing=True,
        max_instances=1,
        coalesce=True,
    )
    _scheduler.add_job(
        _instagram_report_job,
        CronTrigger(day_of_week="mon", hour=9, minute=0),
        id="instagram_report",
        replace_existing=True,
        max_instances=1,
        coalesce=True,
    )
    _scheduler.add_job(
        _instagram_reel_job,
        CronTrigger(day=1, hour=18, minute=0),
        id="instagram_reel",
        replace_existing=True,
        max_instances=1,
        coalesce=True,
    )
    _scheduler.add_job(
        _instagram_stories_job,
        CronTrigger(hour="9-21", minute="10,40"),
        id="instagram_stories",
        replace_existing=True,
        max_instances=1,
        coalesce=True,
    )
    _scheduler.add_job(
        _instagram_token_job,
        CronTrigger(day_of_week="mon", hour=5, minute=0),
        id="instagram_token",
        replace_existing=True,
        max_instances=1,
        coalesce=True,
    )
    # Telegram: nei giorni senza nuovi arrivi, alle 13 e alle 20 un articolo
    # dal catalogo in "Nuovi Arrivi" (telegram_channel.ripesca).
    _scheduler.add_job(
        _telegram_ripesca_job,
        CronTrigger(hour="13,20", minute=0),
        id="telegram_ripesca",
        replace_existing=True,
        max_instances=1,
        coalesce=True,
    )
    # Guida prezzi delle carte Pokémon (pagine pubbliche "quanto vale"):
    # domenica alle 02:00, e pochi minuti dopo l'avvio se e' vuota o fatta
    # da una versione precedente del codice.
    # (next_run_time=None mette il job in pausa: si passa solo se serve.)
    # In pausa con GUIDA_PREZZI_IN_PAUSA: i prezzi della guida restano quelli
    # dell'ultimo aggiornamento finche' non lo si riaccende.
    if GUIDA_PREZZI_IN_PAUSA:
        subito = {"next_run_time": None}
    elif _price_guide_da_rifare():
        subito = {"next_run_time": datetime.now(tz=APP_TZ) + timedelta(minutes=5)}
    else:
        subito = {}
    _scheduler.add_job(
        _price_guide_job,
        CronTrigger(day_of_week="sun", hour=2, minute=0),
        id="price_guide",
        replace_existing=True,
        max_instances=1,
        coalesce=True,
        **subito,
    )
    # Ogni ora: gli articoli nuovi senza blueprint si abbinano alla guida dal titolo.
    _scheduler.add_job(
        _price_guide_abbina_job,
        CronTrigger(minute=25),
        id="price_guide_match",
        replace_existing=True,
        max_instances=1,
        coalesce=True,
    )
    # Ogni ora, dopo l'abbinamento: i blueprint appena trovati si collegano
    # ai prodotti messi a mano su CardTrader, cosi' alla vendita si ritirano.
    _scheduler.add_job(
        _cardtrader_collega_job,
        CronTrigger(minute=35),
        id="cardtrader_link_products",
        replace_existing=True,
        max_instances=1,
        coalesce=True,
    )
    # Ogni 10 minuti: gli ordini non pagati in tempo si annullano e i pezzi
    # tornano in vendita.
    _scheduler.add_job(
        _ordini_scaduti_job,
        IntervalTrigger(minutes=10),
        id="unpaid_orders_expiry",
        replace_existing=True,
        max_instances=1,
        coalesce=True,
    )
    # Ogni notte: via i dati personali scaduti (tempi dell'informativa privacy).
    _scheduler.add_job(
        _pulizia_dati_job,
        CronTrigger(hour=4, minute=40),
        id="data_retention",
        replace_existing=True,
        max_instances=1,
        coalesce=True,
    )
    # Backup giornaliero (SQLite snapshot + tar uploads) alle 03:30 locali
    _scheduler.add_job(
        run_backup,
        CronTrigger(hour=3, minute=30),
        id="daily_backup",
        replace_existing=True,
    )
    _scheduler.start()
    LOGGER.info("Scheduler avviato (tz=%s)", APP_TZ_NAME)


def stop_scheduler() -> None:
    global _scheduler
    if _scheduler is not None:
        _scheduler.shutdown(wait=False)
        _scheduler = None
    from utils import avvisi_job
    avvisi_job.disattiva()
