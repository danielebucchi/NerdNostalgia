"""
Spese di spedizione del sito: base + quota dell'assicurazione dai 50 €.

SPEDIZIONE BASE (sul subtotale articoli):
  fino a  25,00 €    →   6,21 €
  25,01 – 119,99 €   →   6,21 € + 4%, con la parte % fra 1,00 € e un tetto
  da     120,00 €    →  gratis (era 250 € fino a dicembre 2026)

ASSICURAZIONE: dai 50 € la spedizione e' assicurata e costa 5,90 € in piu'
(il compratore puo' togliere la spunta, vedi resolve_insured). Resta a
pagamento anche fra 120 e 249,99 €, con la spedizione gratis: regalare
etichetta E premio da 120 € in su costerebbe quasi il 10% dell'ordine.
Dai 250 € e' inclusa e obbligatoria.
Non e' una scelta del compratore: e' parte del prezzo della spedizione. Una
casella "assicura il pacco" venduta a parte presenterebbe come servizio extra
un diritto che il consumatore ha gia' per legge (il rischio del trasporto e'
del venditore fino alla consegna, art. 63 Codice del Consumo; vietato dall'art.
23 lett. l), e pre-spuntata sarebbe un'opzione a pagamento pre-selezionata.

Le cifre includono il +3,5% applicato anche al listino articoli per coprire
le commissioni di incasso: la commissione si calcola sul totale pagato dal
cliente, spedizione compresa, quindi rincarare i soli articoli lascerebbe
scoperta la parte percentuale sulla spedizione. Resta volutamente fuori il
fisso da 0,35 € per transazione: assorbirlo avrebbe richiesto uno scalino
sulle fasce basse, e si e' scelto di tenerlo a carico nostro.
  Dai 250 € e' inclusa nella spedizione gratuita: il premio ce lo mettiamo
  noi insieme alla spedizione.

Perche' il premio e' una cifra fissa e non una percentuale: fino a 1.500 € di
valore i corrieri applicano un supplemento minimo fisso (~5,68 €), e la
percentuale del 5% scatta solo oltre. Il nostro costo quindi non dipende dal
valore dell'ordine.

Perche' la quota del 4% ha un TETTO: copre l'etichetta (~5,50 €), che costa
uguale per un pacco da 30 € e per uno da 240 €. Senza tetto, su un ordine da
249 € avremmo chiesto 16 € di sola spedizione base.

Se cambiano le tariffe del corriere si ritoccano le costanti qui sotto e le
gemelle in frontend/src/lib/cart.ts (shippingFor). Il totale che fa fede e'
comunque questo: il browser mostra, non decide.
"""
from decimal import ROUND_HALF_UP, Decimal

# Soglia di spedizione gratuita (pubblicizzata sul sito)
FREE_SHIPPING_FROM = Decimal("120.00")
# Da qui l'assicurazione e' compresa (gratis e non si toglie)
INSURANCE_INCLUDED_FROM = Decimal("250.00")
# Da qui in su la spedizione e' assicurata (sempre, non e' una scelta)
INSURED_FROM = Decimal("50.00")
# Premio assicurativo: cifra fissa, non percentuale (vedi docstring)
INSURANCE_FEE = Decimal("5.90")

BASE_SHIPPING = Decimal("6.21")
PERCENT_BAND_FROM = Decimal("25.00")
PERCENT_RATE = Decimal("0.04")
PERCENT_MIN = Decimal("1.00")
# Tetto alla sola quota percentuale: oltre, staremmo solo gonfiando il prezzo
PERCENT_MAX = Decimal("6.21")

CENTS = Decimal("0.01")


def _round(value: Decimal) -> Decimal:
    return value.quantize(CENTS, rounding=ROUND_HALF_UP)


def base_shipping(subtotal) -> Decimal:
    """Spedizione senza assicurazione."""
    amount = Decimal(subtotal or 0)
    if amount <= 0:
        return BASE_SHIPPING
    if amount >= FREE_SHIPPING_FROM:
        return Decimal("0.00")
    if amount <= PERCENT_BAND_FROM:
        return BASE_SHIPPING
    variable = _round(amount * PERCENT_RATE)
    variable = min(max(variable, PERCENT_MIN), PERCENT_MAX)
    return _round(BASE_SHIPPING + variable)


def insurance_fee(subtotal, insured: bool) -> Decimal:
    """Quanto costa l'assicurazione su questo ordine. Zero se non la vuole, e
    zero dai 250 € (li' e' inclusa)."""
    if not insured:
        return Decimal("0.00")
    if Decimal(subtotal or 0) >= INSURANCE_INCLUDED_FROM:
        return Decimal("0.00")
    return INSURANCE_FEE


def resolve_insured(subtotal, insured=None) -> bool:
    """Il pacco viaggia assicurato?
    - sotto i 50 €: no;
    - dai 250 €: si', sempre (spedizione gratuita, il premio e' nostro);
    - in mezzo: si', a meno che il compratore non tolga la spunta (insured
      False). Era obbligatoria; da dicembre 2026 si puo' togliere su
      richiesta di Daniele. Il rischio del trasporto resta comunque nostro
      (Codice del Consumo, art. 63): senza assicurazione un pacco perso lo
      rimborsiamo di tasca nostra."""
    valore = Decimal(subtotal or 0)
    if valore < INSURED_FROM:
        return False
    if valore >= INSURANCE_INCLUDED_FROM:
        return True
    return insured is not False


def calc_shipping(subtotal, insured=None, free_all: bool = False) -> Decimal:
    """Spedizione totale: base + eventuale assicurazione.

    `free_all` e' l'interruttore "spedizione gratuita su tutto" di
    /admin/impostazioni: azzera l'intera riga, assicurazione compresa, come
    se l'ordine avesse superato la soglia di gratuita.
    """
    if free_all:
        return Decimal("0.00")
    chosen = resolve_insured(subtotal, insured)
    return base_shipping(subtotal) + insurance_fee(subtotal, chosen)


def missing_for_free_shipping(subtotal) -> Decimal:
    """Quanto manca alla spedizione gratuita. Zero se ci siamo gia'."""
    amount = Decimal(subtotal or 0)
    if amount >= FREE_SHIPPING_FROM:
        return Decimal("0.00")
    return _round(FREE_SHIPPING_FROM - amount)


# ── Carte in busta ────────────────────────────────────────────────
#
# Una carta da 0,25 € con 6,21 € di corriere non la compra nessuno. Gli
# ordini di SOLE carte, fino a 20 carte e 50 €, possono viaggiare in busta:
#   - busta tracciata  2,50 €
#   - busta non tracciata 1,50 €, solo fino a 20 € (senza tracciamento il
#     rischio di smarrimento e' nostro: lo si tiene sui valori piccoli)
# Il corriere resta sempre disponibile. In busta non c'e' assicurazione (e
# sotto i 50 € non c'e' comunque) ne' locker: si spedisce a casa.
# Gemelle in frontend/src/lib/cart.ts (opzioniSpedizione).

CORRIERE = "corriere"
BUSTA = "busta"
BUSTA_TRACCIATA = "busta_tracciata"
METODI = (CORRIERE, BUSTA_TRACCIATA, BUSTA)

BUSTA_PREZZO = Decimal("1.50")
BUSTA_TRACCIATA_PREZZO = Decimal("2.50")
BUSTA_MAX_CARTE = 20
BUSTA_MAX_VALORE = Decimal("50.00")
BUSTA_NON_TRACCIATA_MAX_VALORE = Decimal("20.00")


def metodi_disponibili(solo_carte: bool, carte: int, subtotal) -> list:
    """I metodi di spedizione per quest'ordine, il corriere sempre."""
    amount = Decimal(subtotal or 0)
    metodi = [CORRIERE]
    if solo_carte and 0 < carte <= BUSTA_MAX_CARTE and amount <= BUSTA_MAX_VALORE:
        metodi.append(BUSTA_TRACCIATA)
        if amount <= BUSTA_NON_TRACCIATA_MAX_VALORE:
            metodi.append(BUSTA)
    return metodi


def costo_busta(metodo: str) -> Decimal:
    return BUSTA_TRACCIATA_PREZZO if metodo == BUSTA_TRACCIATA else BUSTA_PREZZO
