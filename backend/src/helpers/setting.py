"""
Helper per la tabella settings (config runtime chiave/valore).

La SPEC delle chiavi conosciute (default, visibilita' pubblica, label per
l'admin UI) vive qui: e' il posto unico da toccare per aggiungere una chiave.
"""
from typing import Dict, Optional

from fastapi import Depends
from sqlalchemy.orm import Session

from models.db import Setting
from utils.session import get_db

# Chiavi note. `public: True` = esposta su GET /api/settings/public (letta dal
# frontend senza auth). Le altre sono visibili solo all'admin.
SETTINGS_SPEC: Dict[str, dict] = {
    # Le voci del menu admin che non si vogliono vedere (le pagine restano
    # raggiungibili dall'indirizzo). Si sceglie dal menu stesso ("Personalizza
    # menu"), non dalla pagina Impostazioni: e' "interna".
    "admin_menu_nascoste": {
        "default": "/admin/carico-carte,/admin/vendite,/admin/spese",
        "public": False,
        "interna": True,
        "label": "Pagine nascoste dal menu admin",
        "help": "Indirizzi separati da virgola (es. /admin/spese). Si cambia da «Personalizza menu».",
    },
    "paypal_me": {
        "default": "",
        "public": True,
        "label": "Handle PayPal.me",
        "help": "Solo lo username (es. DanieleBucchi). Vuoto = usa il valore "
                "di build NEXT_PUBLIC_PAYPAL_ME (fallback).",
    },
    "payments_enabled": {
        "default": "",
        "public": True,
        "label": "Pagamenti attivi (carrello + PayPal checkout)",
        "help": "true/false. Vuoto = usa il valore di build "
                "NEXT_PUBLIC_PAYMENTS_ENABLED (fallback).",
    },
    "contact_whatsapp": {
        "default": "",
        "public": True,
        "label": "WhatsApp pubblico",
        "help": "Numero per il bottone WhatsApp sulla pagina articolo "
                "(es. 3331234567). Vuoto = bottone nascosto.",
    },
    "contact_email": {
        "default": "nerdnostalgiaita@gmail.com",
        "public": True,
        "label": "Email di contatto",
        "help": "Mostrata nelle pagine pubbliche (privacy, contatti).",
    },
    "newsletter_enabled": {
        "default": "false",
        "public": False,
        "label": "Newsletter settimanale dei nuovi arrivi",
        "help": "true/false. Il venerdi' alle 18 un'email con gli articoli "
                "pubblicati nella settimana, ai clienti che hanno dato il "
                "consenso promozionale. Prima di accenderla, prova l'anteprima "
                "(POST /api/newsletter/preview: arriva solo a te).",
    },
    "instagram_enabled": {
        "default": "false",
        "public": False,
        "label": "Instagram automatico",
        "help": "true/false. Ogni giorno alle 18:30 un carosello con i nuovi "
                "arrivi (fino a 10, i piu' cari) e una Storia per ogni pezzo "
                "sopra la soglia qui sotto. Servono INSTAGRAM_USER_ID e "
                "INSTAGRAM_ACCESS_TOKEN sul server. Cosa uscira': GET "
                "/api/social/instagram/status.",
    },
    "instagram_story_min_price": {
        "default": "20",
        "public": False,
        "label": "Instagram — prezzo minimo per la Storia (€)",
        "help": "Gli articoli da questo prezzo in su hanno anche una Storia "
                "(al massimo 10 al giorno).",
    },
    "buy_offer_fixed": {
        "default": "0.50",
        "public": False,
        "label": "Valuta carte — offerta per le carte economiche (€)",
        "help": "Quanto offriamo per una carta che vale fino alla soglia qui sotto "
                "(pagina pubblica Valuta la tua carta).",
    },
    "buy_bulk_vintage": {
        "default": "7",
        "public": False,
        "label": "Valuta carte — a peso, vintage (€/kg)",
        "help": "Carte sotto i 0,50 € dei set usciti prima di meta' 2003 (Wizards of the Coast, e-Card).",
    },
    "buy_bulk_medio": {
        "default": "5",
        "public": False,
        "label": "Valuta carte — a peso, bordo giallo (€/kg)",
        "help": "Carte sotto i 0,50 € dei set da Rubino e Zaffiro (2003) a Spada e Scudo.",
    },
    "buy_bulk_modern": {
        "default": "3",
        "public": False,
        "label": "Valuta carte — a peso, modern (€/kg)",
        "help": "Carte sotto i 0,50 € dei set da Scarlatto e Violetto (2023) in poi. Le energie a peso "
                "non si comprano.",
    },
    "buy_offer_threshold": {
        "default": "4",
        "public": False,
        "label": "Valuta carte — soglia (€)",
        "help": "Fino a questo valore di mercato si offre la cifra fissa, oltre la percentuale.",
    },
    "buy_offer_percent": {
        "default": "60",
        "public": False,
        "label": "Valuta carte — percentuale oltre la soglia (%)",
        "help": "Oltre la soglia offriamo questa percentuale del valore di mercato "
                "(l'offerta piu' bassa su CardTrader). Si mostra come \"fino a X €\".",
    },
    "buy_credit_bonus": {
        "default": "15",
        "public": False,
        "label": "Valuta carte — in più se pagate in buono (%)",
        "help": "Chi ci vende le carte puo' farsi pagare in buono da spendere sul sito: riceve questa "
                "percentuale in piu' dell'offerta in denaro (60 € in contanti → 69 € in buono con 15). "
                "0 per non mostrarlo.",
    },
    "telegram_admin_chat_id": {
        "default": "",
        "public": False,
        "label": "Telegram — chat privata per le approvazioni",
        "help": "L'id della chat privata con il bot (chi ha premuto Avvia su @NerdNostalgiaBot): li' arrivano "
                "le anteprime da approvare, per esempio la notizia della domenica. Non e' il gruppo.",
    },
    "reel_voce": {
        "default": "",
        "public": False,
        "label": "Reel — voce",
        "help": "true/false. Se true i Reel del quiz \"Indovina il prezzo\" escono parlati (voce ElevenLabs, "
                "con sottotitoli). Serve la chiave ELEVENLABS_API_KEY sul server; se la voce non risponde il "
                "Reel esce comunque, con la sola musica.",
    },
    "fedelta_ogni": {
        "default": "3",
        "public": False,
        "label": "Fedeltà — un codice sconto ogni N ordini",
        "help": "Al 3°, 6°, 9°... ordine pagato dalla stessa email parte in automatico un codice "
                "monouso. 0 per spegnere.",
    },
    "fedelta_sconto": {
        "default": "10",
        "public": False,
        "label": "Fedeltà — sconto del codice (%)",
        "help": "La percentuale del codice fedeltà, valido 90 giorni.",
    },
    "free_shipping_all": {
        "default": "",
        "public": True,
        "label": "Spedizione gratuita su tutto",
        "help": "true/false. Se true azzera le spese di spedizione su ogni "
                "ordine (assicurazione compresa), indipendentemente dagli "
                "scaglioni. Serve per le promozioni e per le prove: si "
                "accende e si spegne da qui, senza deploy.",
    },
    "article_description_footer": {
        "default": "Spedizione tracciata in tutta Italia",
        "public": True,
        "label": "Riga finale descrizione articolo",
        "help": "Mostrata in fondo alla descrizione di OGNI articolo sul "
                "catalogo (non salvata negli articoli: cambiarla qui li "
                "aggiorna tutti). Vuoto per nasconderla.",
    },
    "marketplace_footer_vinted": {
        "default": "Spedizione tracciata\nAltri pezzi su www.nerdnostalgia.store",
        "public": False,
        "label": "Footer descrizione Vinted",
        "help": "Aggiunto in fondo alla descrizione copiata per Vinted.",
    },
    "stripe_enabled": {
        "default": "",
        "public": True,
        "label": "Pagamento con carta (Stripe) attivo",
        "help": "true/false. Se true mostra il bottone 'Paga con carta' al "
                "checkout (accanto a PayPal). Richiede STRIPE_SECRET_KEY lato "
                "server. Vuoto/false = nascosto.",
    },
    "instagram_url": {
        "default": "",
        "public": True,
        "label": "Profilo Instagram (pubblico)",
        "help": "Link al profilo Instagram (es. https://www.instagram.com/tuonome). "
                "Se valorizzato compare 'Seguici su Instagram' nel footer del sito e "
                "nelle email di conferma e di spedizione degli ordini. Vuoto = nascosto.",
    },
    "cardtrader_shop_url": {
        "default": "",
        "public": True,
        "label": "URL shop CardTrader (pubblico)",
        "help": "Link al tuo negozio CardTrader (es. https://www.cardtrader.com/it/"
                "users/tuonome). Se valorizzato, compare nel footer del sito "
                "come 'Trovaci anche su CardTrader'. Vuoto = nascosto.",
    },
    "ebay_fulfillment_policy_id": {
        "default": "",
        "public": False,
        "label": "eBay — Policy di spedizione (ID)",
        "help": "ID della business policy di spedizione (da GET /api/ebay/policies). "
                "Obbligatoria per pubblicare.",
    },
    "ebay_payment_policy_id": {
        "default": "",
        "public": False,
        "label": "eBay — Policy di pagamento (ID)",
        "help": "ID della business policy di pagamento. Obbligatoria per pubblicare.",
    },
    "ebay_return_policy_id": {
        "default": "",
        "public": False,
        "label": "eBay — Policy di reso (ID)",
        "help": "ID della business policy di reso. Obbligatoria per pubblicare.",
    },
    "ebay_merchant_location_key": {
        "default": "",
        "public": False,
        "label": "eBay — Chiave location magazzino",
        "help": "merchantLocationKey della sede di spedizione (da GET /api/ebay/policies).",
    },
    "ebay_default_category_id": {
        "default": "",
        "public": False,
        "label": "eBay — Categoria predefinita (ID)",
        "help": "Categoria eBay di fallback quando non ne troviamo una migliore "
                "(es. carte collezionabili). Da /api/ebay/category-suggestions.",
    },
    "ebay_card_category_id": {
        "default": "183454",
        "public": False,
        "label": "eBay — Categoria carte singole (ID)",
        "help": "Categoria in cui lo scanner carte pubblica le carte "
                "(carte collezionabili singole). Verifica l'ID per il tuo "
                "mercato con /api/ebay/category-suggestions.",
    },
    "card_scanner_game_id": {
        "default": "",
        "public": False,
        "label": "Scanner carte — gioco della sessione",
        "help": "Lo imposta la pagina Scanner carte: vale per gli scan che "
                "arrivano dalla cartella osservata. Vuoto = gioco predefinito.",
    },
    "card_scanner_expansion_id": {
        "default": "",
        "public": False,
        "label": "Scanner carte — espansione fissa della sessione",
        "help": "Lo imposta la pagina Scanner carte. Vuoto = tutte.",
    },
    "cardtrader_footer": {
        "default": "Ask For Photos\nMore product on www.nerdnostalgia.store",
        "public": False,
        "label": "Footer descrizione CardTrader",
        "help": "Aggiunto in fondo alla descrizione dell'inserzione CardTrader "
                "(dopo la descrizione dell'articolo). Vuoto = nessun footer.",
    },
    "cardtrader_default_language": {
        "default": "it",  # vendi soprattutto carte in italiano
        "public": False,
        "label": "CardTrader — lingua predefinita carte",
        "help": "Codice lingua CardTrader usato quando non specifichi la "
                "lingua sulla singola carta (en, fr, de, it, pt, es).",
    },
    "cardtrader_default_game_id": {
        "default": "5",  # 5 = Pokémon (default: vendi soprattutto carte Pokémon)
        "public": False,
        "label": "CardTrader — gioco predefinito (game_id)",
        "help": "ID gioco CardTrader usato per l'auto-match dei blueprint "
                "(es. 5 = Pokémon, 1 = Magic). Vuoto = cerca in tutti i giochi "
                "(più lento e ambiguo). Imposta se vendi soprattutto un gioco.",
    },
    "marketplace_footer_ebay": {
        # Niente link al sito: eBay nasconde le inserzioni che rimandano a
        # vendite fuori da eBay (regola "offerte al di fuori di eBay").
        "default": "Spedizione tracciata",
        "public": False,
        "label": "Footer descrizione eBay",
        "help": "Aggiunto in fondo alla descrizione per eBay. Niente link, email, "
                "telefono o social: eBay nasconde l'inserzione. Le righe che li "
                "contengono vengono comunque scartate.",
    },
}


class SettingHelper:

    def __init__(self, db: Session = Depends(get_db)):
        self.db = db

    def get_value(self, key: str, default: Optional[str] = None) -> str:
        """Valore effettivo: DB se presente e non vuoto, altrimenti il default
        della SPEC (o `default` esplicito per chiavi fuori SPEC)."""
        row = self.db.query(Setting).filter(Setting.key == key).first()
        if row is not None and row.value != "":
            return row.value
        if default is not None:
            return default
        return SETTINGS_SPEC.get(key, {}).get("default", "")

    def get_effective(self, public_only: bool = False) -> Dict[str, str]:
        """Mappa {key: valore effettivo} per tutte le chiavi della SPEC."""
        rows = {s.key: s.value for s in self.db.query(Setting).all()}
        out: Dict[str, str] = {}
        for key, spec in SETTINGS_SPEC.items():
            if public_only and not spec["public"]:
                continue
            value = rows.get(key, "")
            out[key] = value if value != "" else spec["default"]
        return out

    def upsert(self, key: str, value: str) -> None:
        row = self.db.query(Setting).filter(Setting.key == key).first()
        if row is None:
            row = Setting(key=key, value=value)
            self.db.add(row)
        else:
            row.value = value
        self.db.commit()


def get_setting_helper(db: Session = Depends(get_db)) -> SettingHelper:
    return SettingHelper(db=db)
