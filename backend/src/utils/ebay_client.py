"""
Client eBay Sell API (Inventory + Account + Taxonomy).

A differenza di CardTrader (JWT statico), eBay usa OAuth 2.0:
  - credenziali app: EBAY_CLIENT_ID (App ID) + EBAY_CLIENT_SECRET (Cert ID);
  - consenso utente una-tantum → refresh_token (dura ~18 mesi) salvato in
    EBAY_REFRESH_TOKEN; da questo si rinnovano gli access token (~2h),
    cachati in memoria.

EBAY_ENV = sandbox | production (default sandbox: si parte sempre in sandbox).
EBAY_MARKETPLACE_ID = mercato di pubblicazione (default EBAY_IT).

Il flusso di consenso (una volta sola):
  1. GET /api/ebay/consent-url → apri l'URL, accetti col tuo account eBay;
  2. eBay redirige al RuName con ?code=... ;
  3. POST /api/ebay/oauth-exchange {code} → ottieni il refresh_token da
     mettere in EBAY_REFRESH_TOKEN (vault).
"""
import base64
import logging
import os
import time
import urllib.parse
from typing import Any, Dict, List, Optional

import requests

LOGGER = logging.getLogger("ebay")

TIMEOUT = 30
RIPROVA_DOPO = 2  # secondi prima di riprovare un 5xx

# Scope minimi per creare/pubblicare inserzioni e leggere le business policy.
SCOPES = [
    "https://api.ebay.com/oauth/api_scope",
    "https://api.ebay.com/oauth/api_scope/sell.inventory",
    "https://api.ebay.com/oauth/api_scope/sell.account",
]

# Per sponsorizzare le inserzioni (Promoted Listings). A parte: i refresh
# token dati prima non lo hanno, e chiederlo nel rinnovo li farebbe fallire
# tutti. Il consenso nuovo lo include; finche' non lo si rifa' la
# sponsorizzazione salta (con un avviso) e il resto funziona come prima.
MARKETING_SCOPE = "https://api.ebay.com/oauth/api_scope/sell.marketing"
# Visualizzazioni e impressioni delle inserzioni (Analytics): stesso discorso,
# arriva col consenso nuovo e finche' manca la raccolta salta.
ANALYTICS_SCOPE = "https://api.ebay.com/oauth/api_scope/sell.analytics.readonly"


class EbayError(Exception):
    def __init__(self, message: str, status: Optional[int] = None, body: Any = None):
        super().__init__(message)
        self.status = status
        self.body = body
        # Sempre nei log, con la risposta di eBay: chi chiama spesso la
        # trasforma in un 502 e il motivo vero spariva. Il 404 e' spesso
        # atteso (offerta che non esiste ancora): solo informativo.
        LOGGER.log(logging.INFO if status == 404 else logging.WARNING,
                   "eBay: %s %s", message, body if body is not None else "")


def _env() -> str:
    return (os.getenv("EBAY_ENV") or "sandbox").strip().lower()


def is_sandbox() -> bool:
    return _env() != "production"


def _api_base() -> str:
    return "https://api.sandbox.ebay.com" if is_sandbox() else "https://api.ebay.com"


def _auth_host() -> str:
    return "auth.sandbox.ebay.com" if is_sandbox() else "auth.ebay.com"


def _token_url() -> str:
    return f"{_api_base()}/identity/v1/oauth2/token"


def _client_id() -> str:
    return (os.getenv("EBAY_CLIENT_ID") or "").strip()


def _client_secret() -> str:
    return (os.getenv("EBAY_CLIENT_SECRET") or "").strip()


def _runame() -> str:
    return (os.getenv("EBAY_REDIRECT_RUNAME") or "").strip()


def _refresh_token() -> str:
    return (os.getenv("EBAY_REFRESH_TOKEN") or "").strip()


def marketplace_id() -> str:
    return (os.getenv("EBAY_MARKETPLACE_ID") or "EBAY_IT").strip()


def is_configured() -> bool:
    """Pronto per chiamate API: servono credenziali app + refresh token."""
    return bool(_client_id() and _client_secret() and _refresh_token())


def can_start_consent() -> bool:
    """Pronto per avviare il consenso (non serve ancora il refresh token)."""
    return bool(_client_id() and _client_secret() and _runame())


def _basic_auth() -> str:
    raw = f"{_client_id()}:{_client_secret()}".encode()
    return "Basic " + base64.b64encode(raw).decode()


# ── OAuth ──────────────────────────────────────────────────────────

def consent_url(scopes: Optional[List[str]] = None) -> str:
    """URL di consenso da aprire nel browser (login col tuo account eBay)."""
    if not can_start_consent():
        raise EbayError("Config incompleta: servono EBAY_CLIENT_ID/SECRET/REDIRECT_RUNAME")
    params = {
        "client_id": _client_id(),
        "redirect_uri": _runame(),
        "response_type": "code",
        "scope": " ".join(scopes or SCOPES + [MARKETING_SCOPE, ANALYTICS_SCOPE]),
    }
    return f"https://{_auth_host()}/oauth2/authorize?" + urllib.parse.urlencode(params)


def exchange_code(code: str) -> Dict[str, Any]:
    """Scambia il `code` del redirect per access+refresh token.
    Il refresh_token restituito va salvato in EBAY_REFRESH_TOKEN (vault)."""
    if not can_start_consent():
        raise EbayError("Config incompleta per lo scambio del code")
    resp = requests.post(
        _token_url(),
        headers={"Authorization": _basic_auth(), "Content-Type": "application/x-www-form-urlencoded"},
        data={"grant_type": "authorization_code", "code": code, "redirect_uri": _runame()},
        timeout=TIMEOUT,
    )
    if resp.status_code >= 400:
        raise EbayError(f"Scambio code fallito ({resp.status_code})", resp.status_code, _safe_body(resp))
    return resp.json()


# Access token cachati in memoria (rinnovati dal refresh token), uno per
# insieme di scope: quello base e quello con la sponsorizzazione.
_TOKENS: Dict[str, Dict[str, Any]] = {}


def _access_token(scopes: Optional[List[str]] = None) -> str:
    if not is_configured():
        raise EbayError("eBay non configurato: mancano credenziali o refresh token")
    scope = " ".join(scopes or SCOPES)
    now = time.time()
    cached = _TOKENS.get(scope)
    if cached and now < cached["exp"] - 60:  # margine 60s
        return cached["value"]
    resp = requests.post(
        _token_url(),
        headers={"Authorization": _basic_auth(), "Content-Type": "application/x-www-form-urlencoded"},
        data={"grant_type": "refresh_token", "refresh_token": _refresh_token(), "scope": scope},
        timeout=TIMEOUT,
    )
    if resp.status_code >= 400:
        raise EbayError(f"Refresh token fallito ({resp.status_code})", resp.status_code, _safe_body(resp))
    data = resp.json()
    _TOKENS[scope] = {"value": data["access_token"], "exp": now + int(data.get("expires_in", 7200))}
    return data["access_token"]


def _safe_body(resp: requests.Response) -> Any:
    try:
        return resp.json()
    except ValueError:
        return resp.text[:500]


def _request(
    method: str,
    path: str,
    *,
    params: Optional[dict] = None,
    json: Optional[dict] = None,
    extra_headers: Optional[dict] = None,
    scopes: Optional[List[str]] = None,
) -> Any:
    url = f"{_api_base()}{path}"
    headers = {
        "Authorization": f"Bearer {_access_token(scopes)}",
        "Content-Type": "application/json",
        "Accept": "application/json",
        # Lingua contenuti + mercato: molte Sell API vogliono questi header.
        "Content-Language": "it-IT",
        "X-EBAY-C-MARKETPLACE-ID": marketplace_id(),
    }
    if extra_headers:
        headers.update(extra_headers)
    # eBay risponde ogni tanto 500 "errore di sistema" a chiamate valide: le
    # chiamate ripetibili (GET, PUT, DELETE) si riprovano una volta.
    tentativi = 2 if method in ("GET", "PUT", "DELETE") else 1
    for tentativo in range(tentativi):
        try:
            resp = requests.request(method, url, headers=headers, params=params, json=json, timeout=TIMEOUT)
        except requests.RequestException as exc:
            raise EbayError(f"Rete/timeout verso eBay: {exc}") from exc
        if resp.status_code < 500 or tentativo == tentativi - 1:
            break
        time.sleep(RIPROVA_DOPO)
    if resp.status_code == 401:
        raise EbayError("Token eBay non valido/scaduto (401)", 401, _safe_body(resp))
    if resp.status_code >= 400:
        raise EbayError(f"eBay {resp.status_code} su {path}", resp.status_code, _safe_body(resp))
    if not resp.content:
        return None
    try:
        return resp.json()
    except ValueError:
        return resp.text


# ── Account (business policies + location) ─────────────────────────

def fulfillment_policies() -> Any:
    return _request("GET", "/sell/account/v1/fulfillment_policy",
                    params={"marketplace_id": marketplace_id()})


def payment_policies() -> Any:
    return _request("GET", "/sell/account/v1/payment_policy",
                    params={"marketplace_id": marketplace_id()})


def return_policies() -> Any:
    return _request("GET", "/sell/account/v1/return_policy",
                    params={"marketplace_id": marketplace_id()})


def inventory_locations() -> Any:
    return _request("GET", "/sell/inventory/v1/location")


# ── Metadata (condizioni ammesse per categoria) ───────────────────

def item_condition_ids(category_id: str) -> List[int]:
    """Gli ID condizione che eBay accetta nella categoria (es. 1000, 4000):
    cambiano da categoria a categoria (nei videogiochi niente "Usato" 3000)."""
    data = _request("GET", f"/sell/metadata/v1/marketplace/{marketplace_id()}/get_item_condition_policies",
                    params={"filter": f"categoryIds:{{{category_id}}}"})
    ids = []
    for policy in (data or {}).get("itemConditionPolicies") or []:
        for c in policy.get("itemConditions") or []:
            if str(c.get("conditionId") or "").isdigit():
                ids.append(int(c["conditionId"]))
    return ids


# ── Taxonomy (categorie + item specifics) ──────────────────────────

def default_category_tree_id() -> str:
    data = _request("GET", "/commerce/taxonomy/v1/get_default_category_tree_id",
                    params={"marketplace_id": marketplace_id()})
    return (data or {}).get("categoryTreeId", "")


def category_suggestions(tree_id: str, query: str) -> Any:
    return _request("GET", f"/commerce/taxonomy/v1/category_tree/{tree_id}/get_category_suggestions",
                    params={"q": query})


def item_aspects_for_category(tree_id: str, category_id: str) -> Any:
    return _request("GET", f"/commerce/taxonomy/v1/category_tree/{tree_id}/get_item_aspects_for_category",
                    params={"category_id": category_id})


# ── Inventory + Offer + Publish ────────────────────────────────────

def put_inventory_item(sku: str, body: dict) -> Any:
    """PUT /inventory_item/{sku} — crea/sostituisce l'articolo a catalogo."""
    return _request("PUT", f"/sell/inventory/v1/inventory_item/{urllib.parse.quote(sku)}", json=body)


def delete_inventory_item(sku: str) -> Any:
    return _request("DELETE", f"/sell/inventory/v1/inventory_item/{urllib.parse.quote(sku)}")


def get_offers(sku: str) -> Any:
    return _request("GET", "/sell/inventory/v1/offer", params={"sku": sku})


def create_offer(body: dict) -> Any:
    return _request("POST", "/sell/inventory/v1/offer", json=body)


def update_offer(offer_id: str, body: dict) -> Any:
    return _request("PUT", f"/sell/inventory/v1/offer/{offer_id}", json=body)


def publish_offer(offer_id: str) -> Any:
    return _request("POST", f"/sell/inventory/v1/offer/{offer_id}/publish")


def withdraw_offer(offer_id: str) -> Any:
    return _request("POST", f"/sell/inventory/v1/offer/{offer_id}/withdraw")


def delete_offer(offer_id: str) -> Any:
    return _request("DELETE", f"/sell/inventory/v1/offer/{offer_id}")


# ── Inserzioni con varianti (inventory item group) ─────────────────
#
# Piu' articoli (uno SKU ciascuno, con la sua offerta) sotto un'unica
# inserzione: il compratore sceglie la variante da un menu. Il gruppo dice
# per quale caratteristica variano; la pubblicazione e' del gruppo intero.

def get_inventory_item_group(key: str) -> Any:
    return _request("GET", f"/sell/inventory/v1/inventory_item_group/{urllib.parse.quote(key)}")


def put_inventory_item_group(key: str, body: dict) -> Any:
    """PUT /inventory_item_group/{key} — crea/sostituisce il gruppo."""
    return _request("PUT", f"/sell/inventory/v1/inventory_item_group/{urllib.parse.quote(key)}", json=body)


def delete_inventory_item_group(key: str) -> Any:
    """Cancella il gruppo (non gli articoli): gli SKU tornano liberi."""
    return _request("DELETE", f"/sell/inventory/v1/inventory_item_group/{urllib.parse.quote(key)}")


def publish_by_inventory_item_group(key: str) -> Any:
    """Pubblica (o riallinea) l'inserzione del gruppo; risponde col listingId."""
    return _request("POST", "/sell/inventory/v1/offer/publish_by_inventory_item_group",
                    json={"inventoryItemGroupKey": key, "marketplaceId": marketplace_id()})


def withdraw_by_inventory_item_group(key: str) -> Any:
    return _request("POST", "/sell/inventory/v1/offer/withdraw_by_inventory_item_group",
                    json={"inventoryItemGroupKey": key, "marketplaceId": marketplace_id()})


# ── Sponsorizzazione (Promoted Listings Standard) ─────────────────
#
# Ogni inserzione pubblicata entra in una campagna "costo per vendita":
# eBay la mostra di piu' e trattiene la percentuale solo se si vende
# tramite l'annuncio sponsorizzato.

PROMOZIONE_PERCENTUALE = "2.0"
CAMPAGNA_PROMOZIONE = "NerdNostalgia 2%"

_MARKETING = SCOPES + [MARKETING_SCOPE]


def _campagna_promozione() -> str:
    """L'id della campagna al 2%, creata la prima volta che serve."""
    try:
        campagna = _request("GET", "/sell/marketing/v1/ad_campaign/get_campaign_by_name",
                            params={"campaign_name": CAMPAGNA_PROMOZIONE}, scopes=_MARKETING)
    except EbayError as exc:
        if exc.status != 404:
            raise
        campagna = None
    if campagna and campagna.get("campaignStatus") not in ("ENDED", "ENDING_SOON"):
        return campagna["campaignId"]
    if campagna:
        raise EbayError(f"La campagna '{CAMPAGNA_PROMOZIONE}' su eBay e' terminata: riattivala o cancellala")
    _request("POST", "/sell/marketing/v1/ad_campaign", scopes=_MARKETING, json={
        "campaignName": CAMPAGNA_PROMOZIONE,
        "marketplaceId": marketplace_id(),
        "startDate": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "fundingStrategy": {"fundingModel": "COST_PER_SALE", "bidPercentage": PROMOZIONE_PERCENTUALE},
    })
    campagna = _request("GET", "/sell/marketing/v1/ad_campaign/get_campaign_by_name",
                        params={"campaign_name": CAMPAGNA_PROMOZIONE}, scopes=_MARKETING)
    return campagna["campaignId"]


def promuovi(listing_id: Optional[str]) -> bool:
    """Sponsorizza l'inserzione al 2%. Non blocca mai la pubblicazione: se
    non riesce (es. consenso eBay senza sell.marketing) lo scrive nei log e
    torna False. Un'inserzione gia' sponsorizzata conta come riuscita."""
    if not listing_id:
        return False
    try:
        _request("POST", f"/sell/marketing/v1/ad_campaign/{_campagna_promozione()}/ad",
                 scopes=_MARKETING,
                 json={"listingId": str(listing_id), "bidPercentage": PROMOZIONE_PERCENTUALE})
    except EbayError as exc:
        if exc.status == 409:
            return True
        if exc.status in (400, 401) and "scope" in str(exc.body).lower():
            LOGGER.warning("Sponsorizzazione eBay saltata: rifai il consenso eBay (manca sell.marketing)")
        else:
            LOGGER.warning("Sponsorizzazione eBay di %s non riuscita: %s", listing_id, exc)
        return False
    return True


# ── Traffico delle inserzioni (Analytics) ─────────────────────────

_ANALYTICS = SCOPES + [ANALYTICS_SCOPE]
MAX_LISTING_PER_REPORT = 200


def traffico(listing_ids: List[str], dal: str, al: str) -> Dict[str, Dict[str, int]]:
    """Visualizzazioni e impressioni per inserzione tra `dal` e `al`
    (YYYYMMDD, estremi inclusi): {listing_id: {"viste": n, "impressioni": m}}.
    Senza sell.analytics nel consenso il rinnovo del token fallisce: EbayError."""
    out: Dict[str, Dict[str, int]] = {}
    ids = [str(i) for i in dict.fromkeys(listing_ids) if i]
    for i in range(0, len(ids), MAX_LISTING_PER_REPORT):
        blocco = ids[i:i + MAX_LISTING_PER_REPORT]
        data = _request("GET", "/sell/analytics/v1/traffic_report", scopes=_ANALYTICS, params={
            "dimension": "LISTING",
            "metric": "LISTING_VIEWS_TOTAL,LISTING_IMPRESSION_TOTAL",
            "filter": f"marketplace_ids:{{{marketplace_id()}}},date_range:[{dal}..{al}],"
                      f"listing_ids:{{{'|'.join(blocco)}}}",
        }) or {}
        chiavi = [m.get("key") for m in (data.get("header") or {}).get("metrics") or []]
        for rec in data.get("records") or []:
            dim = (rec.get("dimensionValues") or [{}])[0].get("value")
            valori = {k: (v or {}).get("value") for k, v in zip(chiavi, rec.get("metricValues") or [])}
            if dim:
                out[str(dim)] = {"viste": int(valori.get("LISTING_VIEWS_TOTAL") or 0),
                                 "impressioni": int(valori.get("LISTING_IMPRESSION_TOTAL") or 0)}
    return out


# ── Venduti (Marketplace Insights) ─────────────────────────────────
#
# L'unica fonte ufficiale dei prezzi di vendita conclusi. E' un'API ad
# accesso limitato: va chiesta a eBay per l'app (Application Growth
# Check), finche' non e' abilitata risponde 403. Usa un token
# APPLICAZIONE (client credentials), non quello del venditore: i venduti
# altrui non c'entrano col consenso del tuo account.

INSIGHTS_SCOPE = "https://api.ebay.com/oauth/api_scope/buy.marketplace.insights"

_APP_TOKENS: Dict[str, Dict[str, Any]] = {}


def has_app_credentials() -> bool:
    return bool(_client_id() and _client_secret())


def _app_token(scope: str) -> str:
    if not has_app_credentials():
        raise EbayError("eBay non configurato: mancano EBAY_CLIENT_ID/EBAY_CLIENT_SECRET")
    now = time.time()
    cached = _APP_TOKENS.get(scope)
    if cached and now < cached["exp"] - 60:
        return cached["value"]
    resp = requests.post(
        _token_url(),
        headers={"Authorization": _basic_auth(), "Content-Type": "application/x-www-form-urlencoded"},
        data={"grant_type": "client_credentials", "scope": scope},
        timeout=TIMEOUT,
    )
    if resp.status_code >= 400:
        raise EbayError(f"Token applicazione eBay negato ({resp.status_code})",
                        resp.status_code, _safe_body(resp))
    data = resp.json()
    _APP_TOKENS[scope] = {"value": data["access_token"],
                          "exp": now + int(data.get("expires_in", 7200))}
    return data["access_token"]


def active_items_search(query: str, limit: int = 50, category_id: Optional[str] = None) -> List[dict]:
    """Le inserzioni ancora in vendita che corrispondono alla ricerca (API
    Browse, col permesso base dell'applicazione: nessuna approvazione).
    Solo da venditori in Italia e a prezzo fisso, come i venduti. Ogni voce:
    title, price{value,currency}, legacyItemId, itemWebUrl."""
    params: Dict[str, Any] = {"q": query, "limit": limit,
                              "filter": "itemLocationCountry:IT,buyingOptions:{FIXED_PRICE}"}
    if category_id:
        params["category_ids"] = category_id
    try:
        resp = requests.get(
            f"{_api_base()}/buy/browse/v1/item_summary/search",
            headers={"Authorization": f"Bearer {_app_token(SCOPES[0])}",
                     "X-EBAY-C-MARKETPLACE-ID": marketplace_id(), "Accept": "application/json"},
            params=params, timeout=TIMEOUT,
        )
    except requests.RequestException as exc:
        raise EbayError(f"Rete/timeout verso eBay: {exc}") from exc
    if resp.status_code >= 400:
        raise EbayError(f"eBay {resp.status_code} sulle inserzioni attive", resp.status_code, _safe_body(resp))
    return (resp.json() or {}).get("itemSummaries") or []


def sold_items_search(query: str, limit: int = 50, category_id: Optional[str] = None) -> List[dict]:
    """Vendite concluse negli ultimi 90 giorni che corrispondono alla
    ricerca. Ogni voce: title, lastSoldPrice{value,currency},
    lastSoldDate, itemWebUrl, totalSoldQuantity."""
    # Solo venduti da venditori in Italia: i prezzi esteri (spedizione,
    # mercato diverso) falsano la media di quello che qui si incassa.
    params: Dict[str, Any] = {"q": query, "limit": limit, "filter": "itemLocationCountry:IT"}
    if category_id:
        params["category_ids"] = category_id
    url = f"{_api_base()}/buy/marketplace_insights/v1_beta/item_sales/search"
    try:
        resp = requests.get(
            url,
            headers={
                "Authorization": f"Bearer {_app_token(INSIGHTS_SCOPE)}",
                "X-EBAY-C-MARKETPLACE-ID": marketplace_id(),
                "Accept": "application/json",
            },
            params=params,
            timeout=TIMEOUT,
        )
    except requests.RequestException as exc:
        raise EbayError(f"Rete/timeout verso eBay: {exc}") from exc
    if resp.status_code == 403:
        raise EbayError(
            "Marketplace Insights non abilitata per questa app eBay: va richiesta "
            "a eBay. Nel frattempo inserisci i venduti a mano.",
            403, _safe_body(resp),
        )
    if resp.status_code >= 400:
        raise EbayError(f"eBay {resp.status_code} sui venduti", resp.status_code, _safe_body(resp))
    return (resp.json() or {}).get("itemSales") or []
