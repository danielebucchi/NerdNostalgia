"""
Invio email via SMTP (Gmail App Password compatibile).

Configurazione via env:
  SMTP_HOST       (default: smtp.gmail.com)
  SMTP_PORT       (default: 587)
  SMTP_USER       email mittente (es. nerdnostalgiaita@gmail.com)
  SMTP_PASSWORD   Gmail "app password" (16 char senza spazi)
  EMAIL_FROM      header From (default: SMTP_USER)
  EMAIL_TO_ADMIN  destinatario notifiche admin
                  (default: nerdnostalgiaita@gmail.com)
  EMAIL_ENABLED   '1' per abilitare l'invio (default '1')

Se le credenziali non sono configurate, log warning e ritorna False
SENZA sollevare eccezione (l'inquiry deve essere salvata comunque).
"""
from __future__ import annotations

import logging
import os
import html as _html
import smtplib
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from decimal import Decimal
from typing import Optional

from utils import email_guard

LOGGER = logging.getLogger("email")

DEFAULT_ADMIN_EMAIL = "nerdnostalgiaita@gmail.com"



# Come si spedisce: le carte possono viaggiare in busta (helpers/shipping).
_BUSTE = {"busta": "In busta non tracciata a", "busta_tracciata": "In busta tracciata a"}


def _titolo_spedizione(order) -> str:
    return _BUSTE.get(getattr(order, "shipping_method", None) or "", "Spedizione a")

def _whatsapp_url(phone: Optional[str], default_text: str = "") -> Optional[str]:
    """Converte un numero di telefono in URL wa.me.

    Regole conservative: normalizza solo se il numero sembra italiano
    (10 cifre che cominciano con 3 = cellulare; o 12 cifre che cominciano
    con 39). Per altri formati restituisce None così l'email mostra solo
    il classico tel: link senza promettere WhatsApp che potrebbe non
    esistere.
    """
    if not phone:
        return None
    digits = "".join(ch for ch in phone if ch.isdigit())
    if not digits:
        return None
    # 00 prefix → toglilo
    if digits.startswith("00"):
        digits = digits[2:]
    # Cellulare italiano "333 1234567" → prefix 39
    if len(digits) == 10 and digits.startswith("3"):
        digits = "39" + digits
    # 12 cifre con prefix 39 → ok
    if len(digits) == 12 and digits.startswith("39"):
        url = f"https://wa.me/{digits}"
        if default_text:
            from urllib.parse import quote
            url += f"?text={quote(default_text)}"
        return url
    # Numero non riconosciuto come italiano: prudente, no WA
    return None


def _saluto(nome_completo) -> str:
    """Apertura formale delle email ai clienti.

    Nome e cognome per intero: "Gentile Mario" col solo nome di battesimo
    e' una via di mezzo che non sta ne' di qua ne' di la'. Senza nome si
    ripiega su "Cliente", che e' impersonale ma mai sbagliato.
    """
    nome = (nome_completo or "").strip()
    return f"Gentile {nome}," if nome else "Gentile Cliente,"


def _h(valore) -> str:
    """Neutralizza il testo altrui prima di metterlo dentro una email HTML.

    Senza, chi scrive dal form contatti puo' chiudere il <pre> e infilare
    nel messaggio che arriva a me un link suo: un'email di phishing
    partita davvero dal mio sito, che supera ogni controllo antispam
    perche' il mittente e' autentico. Lo stesso vale per il nome o
    l'indirizzo scritti in un ordine.

    Va chiamata SOLO nei corpi HTML: nel testo semplice trasformerebbe
    le apostrofi in &#x27; e si leggerebbe peggio di prima.
    """
    return _html.escape(str(valore if valore is not None else ""), quote=True)


def _config() -> dict:
    return {
        "host": os.getenv("SMTP_HOST", "smtp.gmail.com"),
        "port": int(os.getenv("SMTP_PORT", "587")),
        "user": os.getenv("SMTP_USER", ""),
        "password": os.getenv("SMTP_PASSWORD", ""),
        "from_addr": os.getenv("EMAIL_FROM") or os.getenv("SMTP_USER", ""),
        "to_admin": os.getenv("EMAIL_TO_ADMIN", DEFAULT_ADMIN_EMAIL),
        "enabled": os.getenv("EMAIL_ENABLED", "1") == "1",
        # Dirotta OGNI destinatario su un solo indirizzo. Serve a vedere le
        # email vere senza spedirle a chi non le ha chieste: in prova i
        # destinatari sono inventati, e le email a domini inesistenti
        # tornano indietro come bounce — che e' uno dei motivi per cui poi
        # quelle vere finiscono nello spam.
        "redirect_to": os.getenv("EMAIL_REDIRECT_TO", "").strip(),
    }


def _mascherata(email: str) -> str:
    """"mario.rossi@x.it" → "ma***@x.it": nei log basta riconoscerla."""
    locale, _, dominio = (email or "").partition("@")
    return f"{locale[:2]}***@{dominio}" if dominio else "***"


def send_email(
    *,
    to: str,
    subject: str,
    text_body: str,
    html_body: Optional[str] = None,
    reply_to: Optional[str] = None,
    critica: bool = False,
    disiscrizione: Optional[str] = None,
) -> bool:
    """Invia una email. Ritorna True se inviata, False altrimenti (con log).

    Non solleva eccezione: chi chiama non deve preoccuparsi del fallimento,
    l'azione principale (es. salvataggio inquiry) prosegue comunque.

    `critica` salta il freno sugli invii: vale per le email legate a un
    ordine pagato, dove perdere il messaggio costa un cliente vero. Per
    abusarne bisognerebbe pagare un ordine a ogni email, quindi quella
    strada si difende da sola.

    `disiscrizione`: URL https che revoca il consenso con un POST (solo per
    le email commerciali). Diventa List-Unsubscribe + List-Unsubscribe-Post
    (RFC 8058): Gmail, Outlook e Apple Mail mostrano "Annulla iscrizione"
    accanto al mittente, e un clic basta. Le email di servizio non lo hanno.
    """
    cfg = _config()
    if not cfg["enabled"]:
        LOGGER.info("Email disabilitata (EMAIL_ENABLED=0)")
        return False

    # Prima di qualsiasi lavoro: se il freno dice no, non si apre nemmeno
    # la connessione SMTP. Si conta il destinatario vero, non quello
    # dirottato, se no in prova tutto sembrerebbe diretto a un indirizzo
    # solo e il freno scatterebbe al quinto messaggio.
    if not email_guard.consenti(to, critica=critica):
        return False

    destinatario = to
    if cfg["redirect_to"]:
        LOGGER.info("Email per %s dirottata su %s", _mascherata(to), cfg["redirect_to"])
        # L'indirizzo vero finisce nell'oggetto: altrimenti in casella si
        # ritrovano dieci messaggi identici e non si capisce chi doveva
        # riceverli.
        subject = f"[→ {to}] {subject}"
        destinatario = cfg["redirect_to"]
    if not cfg["user"] or not cfg["password"]:
        LOGGER.warning(
            "SMTP non configurato: imposta SMTP_USER e SMTP_PASSWORD. "
            "Email non inviata a %s.", to,
        )
        return False

    msg = MIMEMultipart("alternative")
    msg["Subject"] = subject
    msg["From"] = cfg["from_addr"]
    msg["To"] = destinatario
    if reply_to:
        msg["Reply-To"] = reply_to
    if disiscrizione:
        msg["List-Unsubscribe"] = f"<{disiscrizione}>"
        msg["List-Unsubscribe-Post"] = "List-Unsubscribe=One-Click"

    msg.attach(MIMEText(text_body, "plain", "utf-8"))
    if html_body:
        msg.attach(MIMEText(html_body, "html", "utf-8"))

    try:
        with smtplib.SMTP(cfg["host"], cfg["port"], timeout=15) as smtp:
            smtp.ehlo()
            smtp.starttls()
            smtp.ehlo()
            smtp.login(cfg["user"], cfg["password"])
            smtp.send_message(msg)
        LOGGER.info("Email inviata a %s (subject=%r)", _mascherata(destinatario), subject)
        return True
    except Exception as exc:  # noqa: BLE001
        LOGGER.exception("SMTP send failed: %s", exc)
        return False


def send_inquiry_notification(
    inquiry,
    article_title: Optional[str] = None,
    article_url: Optional[str] = None,
) -> bool:
    """Notifica all'admin di una nuova richiesta dal form 'Chiedi info'."""
    cfg = _config()
    to_admin = cfg["to_admin"]

    subject_short = (
        inquiry.subject
        or (f"Info su {article_title}" if article_title else "Nuova richiesta")
    )
    article_block_text = ""
    article_block_html = ""
    if article_title:
        article_block_text = f"\nArticolo: {article_title}"
        if article_url:
            article_block_text += f"\nLink: {article_url}"
        article_block_html = (
            f"<p><strong>Articolo:</strong> {_h(article_title)}"
            + (f' (<a href="{_h(article_url)}">apri</a>)' if article_url else "")
            + "</p>"
        )

    text_body = f"""Nuova richiesta da NerdNostalgia
--------------------------------
Da: {inquiry.name} <{inquiry.email}>
{f"Tel: {inquiry.phone}" if inquiry.phone else ""}
Oggetto: {subject_short}{article_block_text}

Messaggio:
{inquiry.message}

--
Apri nell'admin: /admin/inquiries/{inquiry.id}
"""

    html_body = f"""<html><body style="font-family: sans-serif; max-width: 600px; margin: auto;">
  <h2 style="color: #e879a8;">✉ Nuova richiesta da NerdNostalgia</h2>
  <p>
    <strong>Da:</strong> {_h(inquiry.name)}
    &lt;<a href="mailto:{_h(inquiry.email)}">{_h(inquiry.email)}</a>&gt;<br>
    {f"<strong>Tel:</strong> {_h(inquiry.phone)}<br>" if inquiry.phone else ""}
    <strong>Oggetto:</strong> {_h(subject_short)}
  </p>
  {article_block_html}
  <hr>
  <p><strong>Messaggio:</strong></p>
  <pre style="white-space: pre-wrap; background: #fbf7f4; padding: 12px; border-radius: 8px;">{_h(inquiry.message)}</pre>
  <hr>
  <p style="font-size: 0.85em; color: #888;">
    Apri nell'admin: <code>/admin/inquiries/{inquiry.id}</code>
  </p>
</body></html>"""

    return send_email(
        to=to_admin,
        subject=f"[NerdNostalgia] {subject_short}",
        text_body=text_body,
        html_body=html_body,
        reply_to=inquiry.email,
    )


def _sconto(order) -> float:
    """Lo sconto del codice sull'ordine (0 se nessuno)."""
    return float(getattr(order, "sconto", 0) or 0)


def _codice_sconto(order) -> str:
    return getattr(order, "codice_sconto", "") or ""


def _site_url() -> str:
    """URL pubblico del sito, per costruire i link agli articoli."""
    return (os.getenv("SITE_PUBLIC_URL") or "https://nerdnostalgia.store").rstrip("/")


def send_order_notification(order) -> bool:
    """Notifica all'admin che un ordine e' stato PAGATO: dati compratore,
    articoli e tutto il necessario per comprare l'etichetta.

    Parte UNA volta sola, all'incasso. Prima ne partivano due (creazione +
    pagamento) e si somigliavano troppo per distinguerle a colpo d'occhio.
    Gli ordini creati ma mai pagati restano visibili in /admin/ordini:
    non c'e' niente da fare finche' non arrivano i soldi.
    """
    cfg = _config()
    to_admin = cfg["to_admin"]

    items_lines: list[str] = []
    items_html: list[str] = []
    for it in order.items:
        line = f"  - {it.title_snapshot} × {_h(it.quantity)} → € {float(it.price_snapshot):.2f}"
        items_lines.append(line)
        # Link all'articolo: serve a ritrovarlo subito per prepararlo
        link = f"{_site_url()}/articles/{it.article_id}" if it.article_id else None
        if link:
            items_lines.append(f"    {link}")
        items_html.append(
            f"<li><strong>{_h(it.title_snapshot)}</strong> × {_h(it.quantity)}"
            f" → € {float(it.price_snapshot):.2f}"
            + (f"<br><a href='{_h(link)}' style='font-size:0.85em;'>{_h(link)}</a>" if link else "")
            + "</li>"
        )

    wa_url = _whatsapp_url(
        order.buyer_phone,
        # Lo legge il compratore su WhatsApp: stesso registro delle email.
        default_text=f"Buongiorno {order.buyer_name or ''}, La contattiamo da "
        f"Nerd Nostalgia in merito al Suo ordine #{order.id}.",
    )
    text_body = f"""Ordine #{order.id} PAGATO — {order.buyer_name}
==========================================

Compratore
----------
{order.buyer_name}
Email: {order.buyer_email}
{f"Tel:   {order.buyer_phone}" if order.buyer_phone else ""}
{f"WhatsApp: {wa_url}" if wa_url else ""}

{"Ritiro al locker InPost" if order.inpost_point_id else _titolo_spedizione(order)}
-----------------------
{f'{order.inpost_point_name or "Locker InPost"} (codice {order.inpost_point_id})' + chr(10) if order.inpost_point_id else ""}{order.buyer_name}
{order.ship_street}
{order.ship_postal_code} {order.ship_city}{f" ({order.ship_province})" if order.ship_province else ""}
{order.ship_country}

Articoli
--------
{chr(10).join(items_lines)}

Totali
------
Subtotale:  € {float(order.subtotal):.2f}
{f"Sconto ({_codice_sconto(order)}): - € {_sconto(order):.2f}" + chr(10) if _sconto(order) > 0 else ""}Spedizione: € {float(order.shipping_total):.2f}{f" (di cui assicurazione € {float(order.insurance_fee):.2f})" if order.insured and order.insurance_fee else " — ASSICURATA" if order.insured else ""}
TOTALE:     € {float(order.grand_total):.2f} {order.currency}

{f"Note: {order.notes}" if order.notes else ""}

Crea la spedizione su Packlink: https://pro.packlink.it/private/shipments/new

Dati destinatario da incollare
------------------------------
Nome:      {order.buyer_name}
Indirizzo: {order.ship_street}
CAP:       {order.ship_postal_code}
Citta':    {order.ship_city}
Provincia: {order.ship_province or "-"}
Paese:     {order.ship_country}
Telefono:  {order.buyer_phone or "NON FORNITO"}
Email:     {order.buyer_email}
Assicurazione: {"SI - valore " + f"{float(order.subtotal):.2f} EUR" if order.insured else "no"}

Pagamento incassato. Dettaglio ordine: /admin/ordini/{order.id}
"""

    html_body = f"""<html><body style="font-family: sans-serif; max-width: 640px; margin: auto;">
  <h2 style="color: #e879a8;">🛒 Nuovo ordine #{order.id}</h2>

  <h3 style="color:#3d2a5c; border-bottom: 1px solid #eee; padding-bottom: 4px;">Compratore</h3>
  <p>
    <strong>{_h(order.buyer_name)}</strong><br>
    Email: <a href="mailto:{_h(order.buyer_email)}">{_h(order.buyer_email)}</a><br>
    {f"Tel: <a href='tel:{_h(order.buyer_phone)}'>{_h(order.buyer_phone)}</a><br>" if order.buyer_phone else ""}
  </p>
  <!-- Bottoni contatto rapido: tap-to-mail / tap-to-call / WhatsApp -->
  <div style="margin: 10px 0 16px;">
    <a href="mailto:{_h(order.buyer_email)}?subject=Ordine%20%23{order.id}%20NerdNostalgia"
       style="display:inline-block; background:#a890d8; color:white; padding:8px 14px; border-radius:999px; text-decoration:none; font-weight:bold; font-size:0.85em; margin-right:6px; margin-bottom:6px;">
      ✉ Email
    </a>
    {f'''<a href="tel:{_h(order.buyer_phone)}"
       style="display:inline-block; background:#7dd3c0; color:white; padding:8px 14px; border-radius:999px; text-decoration:none; font-weight:bold; font-size:0.85em; margin-right:6px; margin-bottom:6px;">
      📞 Chiama
    </a>''' if order.buyer_phone else ''}
    {f'''<a href="{_h(wa_url)}" target="_blank"
       style="display:inline-block; background:#25D366; color:white; padding:8px 14px; border-radius:999px; text-decoration:none; font-weight:bold; font-size:0.85em; margin-right:6px; margin-bottom:6px;">
      💬 WhatsApp
    </a>''' if wa_url else ''}
  </div>

  <h3 style="color:#3d2a5c; border-bottom: 1px solid #eee; padding-bottom: 4px;">{"Ritiro al locker InPost" if order.inpost_point_id else _h(_titolo_spedizione(order))}</h3>
  <address style="background:#fbf7f4; padding:10px 14px; border-radius:8px; font-style:normal;">
    {f'<strong>{_h(order.inpost_point_name or "Locker InPost")}</strong><br><code style="background:#eee; padding:1px 5px; border-radius:4px;">{_h(order.inpost_point_id)}</code><br>' if order.inpost_point_id else ""}
    <strong>{_h(order.buyer_name)}</strong><br>
    {_h(order.ship_street)}<br>
    {_h(order.ship_postal_code)} {_h(order.ship_city)}{f" ({_h(order.ship_province)})" if order.ship_province else ""}<br>
    {_h(order.ship_country)}
  </address>

  <h3 style="color:#3d2a5c; border-bottom: 1px solid #eee; padding-bottom: 4px;">Articoli</h3>
  <ul>
    {''.join(items_html)}
  </ul>

  <table style="margin-top:12px;">
    <tr><td>Subtotale</td><td style="text-align:right; padding-left:24px;">€ {float(order.subtotal):.2f}</td></tr>
    {f'<tr><td>Sconto ({_h(_codice_sconto(order))})</td><td style="text-align:right; padding-left:24px;">- € {_sconto(order):.2f}</td></tr>' if _sconto(order) > 0 else ""}
    <tr>
      <td>Spedizione{' <strong style="color:#7dd1b8;">🛡 assicurata</strong>' if order.insured else ''}</td>
      <td style="text-align:right; padding-left:24px;">€ {float(order.shipping_total):.2f}</td>
    </tr>
    <tr style="font-weight:bold; font-size:1.1em; color:#e879a8;">
      <td>TOTALE</td>
      <td style="text-align:right; padding-left:24px;">€ {float(order.grand_total):.2f} {_h(order.currency)}</td>
    </tr>
  </table>

  {f'<h3 style="color:#3d2a5c;">Note compratore</h3><pre style="white-space:pre-wrap; background:#fbf7f4; padding:12px; border-radius:8px;">{_h(order.notes)}</pre>' if order.notes else ""}

  <hr>
  <h3 style="color:#3d2a5c;">Spedizione</h3>
  <p>
    <a href="https://pro.packlink.it/private/shipments/new"
       style="display:inline-block; background:#7dd1b8; color:#15322a; padding:10px 18px; border-radius:999px; text-decoration:none; font-weight:bold;">
      📦 Crea la spedizione su Packlink
    </a>
  </p>
  <p style="font-size:0.85em; color:#888; margin-top:-4px;">
    Packlink non accetta i dati dal link: il riquadro qui sotto è fatto per
    essere selezionato e incollato campo per campo.
  </p>
  <pre style="background:#fbf7f4; border:1px solid #e7e0f0; border-radius:8px; padding:12px; font-size:0.85em; line-height:1.6; white-space:pre-wrap; color:#3d2a5c;">Nome:      {_h(order.buyer_name)}
Indirizzo: {_h(order.ship_street)}
CAP:       {_h(order.ship_postal_code)}
Città:     {_h(order.ship_city)}
Provincia: {_h(order.ship_province or "-")}
Paese:     {_h(order.ship_country)}
Telefono:  {_h(order.buyer_phone or "NON FORNITO")}
Email:     {_h(order.buyer_email)}</pre>
  {f'<p style="background:#e0f5ec; border-left:3px solid #7dd1b8; padding:8px 12px; font-size:0.9em;">🛡 <strong>Spedizione assicurata</strong> — il compratore ha pagato il premio ({float(order.insurance_fee):.2f} €). Dichiara un valore di <strong>{float(order.subtotal):.2f} €</strong> quando compri l&apos;etichetta.</p>' if order.insured else '<p style="font-size:0.85em; color:#888;">Spedizione non assicurata: il compratore non l&apos;ha richiesta.</p>'}
  <p style="font-size: 0.85em; color: #888;">
    Pagamento incassato. Dettaglio ordine:
    <code>/admin/ordini/{order.id}</code>
  </p>
</body></html>"""

    return send_email(
        to=to_admin,
        critica=True,  # un ordine incassato devo saperlo, sempre
        subject=(
            f"[NerdNostalgia] Ordine #{order.id} PAGATO — "
            f"{order.buyer_name} — € {float(order.grand_total):.2f}"
        ),
        text_body=text_body,
        html_body=html_body,
        reply_to=order.buyer_email,
    )


def _instagram(order) -> str:
    """Il profilo Instagram dalle impostazioni (vuoto = niente invito).
    Solo nelle email che non sono di servizio (es. la richiesta di
    recensione): conferma e spedizione restano senza inviti commerciali."""
    try:
        from sqlalchemy.orm import object_session
        from helpers.setting import SettingHelper
        db = object_session(order)
        return (SettingHelper(db=db).get_value("instagram_url", default="") or "").strip() if db else ""
    except Exception:  # noqa: BLE001 — l'invito non deve mai fermare l'email
        return ""


def _invito_instagram_html(url: str) -> str:
    if not url:
        return ""
    return (f'<p style="background:#fde7f0; border-radius:8px; padding:10px 14px;">📸 Se Le fa piacere, '
            f'può seguirci su <a href="{_h(url)}">Instagram</a>, dove pubblichiamo ogni giorno i nuovi arrivi.</p>')


def _invito_instagram_testo(url: str) -> str:
    return (f"\nSe Le fa piacere, può seguirci su Instagram, dove pubblichiamo ogni giorno i nuovi arrivi:\n{url}\n"
            if url else "")


def send_order_confirmation(order) -> bool:
    from utils.azienda import firma
    """Conferma d'ordine al COMPRATORE, mandata quando il pagamento risulta
    incassato.

    Finora riceveva solo una conferma dentro PayPal: niente che gli dicesse
    cosa ha comprato, da chi e a chi scrivere se qualcosa non va. Teniamo
    `reply_to` sulla nostra casella, cosi' rispondendo scrive direttamente
    a noi.
    """
    if getattr(order, "gift_card", None):
        return _send_gift_card_confirmation(order)
    cfg = _config()

    items_lines: list[str] = []
    items_html: list[str] = []
    for it in order.items:
        items_lines.append(
            f"  - {it.title_snapshot} × {_h(it.quantity)} → € {float(it.price_snapshot):.2f}"
        )
        link = f"{_site_url()}/articles/{it.article_id}" if it.article_id else None
        items_html.append(
            f"<li><strong>{_h(it.title_snapshot)}</strong> × {_h(it.quantity)}"
            f" → € {float(it.price_snapshot):.2f}"
            + (f"<br><a href='{_h(link)}' style='font-size:0.85em;'>dettagli dell&apos;articolo</a>" if link else "")
            + "</li>"
        )

    saluto = _saluto(order.buyer_name)
    assicurata = bool(order.insured)
    consegna_txt = (
        f"Ritiro presso il locker InPost {order.inpost_point_name or ''} "
        f"(codice {order.inpost_point_id})"
        if order.inpost_point_id
        else "Spedizione all'indirizzo indicato"
    )

    text_body = f"""{saluto}

La ringraziamo per il Suo ordine. Le confermiamo di aver ricevuto il
pagamento: l'ordine #{order.id} è stato registrato correttamente.

Riepilogo dell'ordine
---------------------
{chr(10).join(items_lines)}

Importi
-------
Subtotale:  EUR {float(order.subtotal):.2f}
{f"Sconto ({_codice_sconto(order)}): - EUR {_sconto(order):.2f}" + chr(10) if _sconto(order) > 0 else ""}Spedizione: EUR {float(order.shipping_total):.2f}{" (assicurata)" if assicurata else ""}
TOTALE:     EUR {float(order.grand_total):.2f}

Consegna
--------
{consegna_txt}
{order.ship_street}
{order.ship_postal_code} {order.ship_city}{f" ({order.ship_province})" if order.ship_province else ""}

Procederemo con la preparazione del pacco e Le invieremo una comunicazione
al momento della spedizione, con il relativo codice di tracciamento.

Per qualsiasi necessità può rispondere direttamente a questo messaggio.

Condizioni di vendita: {_site_url()}/condizioni-di-vendita
Diritto di recesso (14 giorni dalla consegna) e modulo: {_site_url()}/resi
Per recedere direttamente dal sito: {_site_url()}/recesso

Nota: qualora questa comunicazione fosse stata recapitata fra la posta
indesiderata, La invitiamo a contrassegnare il mittente come attendibile,
affinché anche l'avviso di spedizione Le venga consegnato regolarmente.

{firma()}

Cordiali saluti
Nerd Nostalgia
{_site_url()}
"""

    html_body = f"""<html><body style="font-family: sans-serif; max-width: 640px; margin: auto; color:#3d2a5c;">
  <h2 style="color: #e879a8;">Conferma dell&apos;ordine #{order.id}</h2>
  <p>{_h(saluto)}</p>
  <p>La ringraziamo per il Suo ordine. Le confermiamo di aver ricevuto il
     pagamento. Procederemo con la preparazione del pacco e Le invieremo una
     comunicazione al momento della spedizione.</p>

  <h3 style="border-bottom:1px solid #eee; padding-bottom:4px;">Riepilogo dell&apos;ordine</h3>
  <ul>{''.join(items_html)}</ul>

  <table style="margin-top:12px;">
    <tr><td>Subtotale</td><td style="text-align:right; padding-left:24px;">€ {float(order.subtotal):.2f}</td></tr>
    {f'<tr><td>Sconto ({_h(_codice_sconto(order))})</td><td style="text-align:right; padding-left:24px;">- € {_sconto(order):.2f}</td></tr>' if _sconto(order) > 0 else ""}
    <tr>
      <td>Spedizione{' <strong style="color:#7dd1b8;">assicurata</strong>' if assicurata else ''}</td>
      <td style="text-align:right; padding-left:24px;">€ {float(order.shipping_total):.2f}</td>
    </tr>
    <tr style="font-weight:bold; font-size:1.1em; color:#e879a8;">
      <td>TOTALE</td>
      <td style="text-align:right; padding-left:24px;">€ {float(order.grand_total):.2f}</td>
    </tr>
  </table>

  <h3 style="border-bottom:1px solid #eee; padding-bottom:4px; margin-top:20px;">Consegna</h3>
  <address style="background:#fbf7f4; padding:10px 14px; border-radius:8px; font-style:normal;">
    {_h(consegna_txt)}<br>
    {_h(order.ship_street)}<br>
    {_h(order.ship_postal_code)} {_h(order.ship_city)}{f" ({_h(order.ship_province)})" if order.ship_province else ""}
  </address>

  <p style="margin-top:20px;">
    Per qualsiasi necessita' puo' <strong>rispondere direttamente a questo
    messaggio</strong>.
  </p>
  <p style="font-size:0.9em;">
    Le <a href="{_site_url()}/condizioni-di-vendita">condizioni di vendita</a> applicate al Suo ordine e il
    <a href="{_site_url()}/resi">diritto di recesso</a> (14 giorni dalla consegna, con il modulo) sono sempre
    consultabili sul sito. Per recedere basta la pagina <a href="{_site_url()}/recesso">Recedi dal contratto</a>.
  </p>
  <p style="background:#fff4a8; border-radius:8px; padding:10px 14px; font-size:0.9em;">
    📬 <strong>Questo messaggio e&apos; finito fra la posta indesiderata?</strong>
    La invitiamo a contrassegnare il mittente come attendibile, affinche&apos;
    anche l&apos;avviso di spedizione Le venga consegnato regolarmente.
  </p>
  <p style="color:#888; font-size:0.9em;">
    Nerd Nostalgia · <a href="{_site_url()}">{_site_url()}</a><br>{_h(firma())}
  </p>
</body></html>"""

    return send_email(
        to=order.buyer_email,
        critica=True,  # ordine pagato: perderla costa un cliente vero
        subject=f"Conferma dell'ordine #{order.id} — Nerd Nostalgia",
        text_body=text_body,
        html_body=html_body,
        reply_to=cfg["to_admin"],
    )


def send_withdrawal_receipt(order, nome: str, articoli: str, quando) -> bool:
    """Conferma di ricezione del recesso fatto dal sito, su supporto
    durevole: contenuto della dichiarazione, data e ora."""
    from utils.azienda import firma
    quando_txt = f"{quando:%d/%m/%Y alle %H:%M} (UTC)"
    text_body = f"""Gentile {nome},

abbiamo ricevuto il Suo recesso dall'ordine #{order.id}, inviato dal sito il {quando_txt}.

Dichiarazione ricevuta:
"Con la presente notifico il recesso dal contratto di vendita dei seguenti beni: {articoli}.
Ordine n. {order.id} del {order.created_at:%d/%m/%Y}."

Come proseguire:
- rispedisca gli articoli entro 14 giorni da oggi all'indirizzo indicato nella pagina
  {_site_url()}/resi (le spese di restituzione sono a Suo carico);
- Le rimborseremo quanto pagato, spedizione standard compresa, entro 14 giorni da oggi, con lo
  stesso metodo di pagamento. Possiamo attendere di ricevere gli articoli, o la prova della
  spedizione, prima del rimborso.

Per qualsiasi domanda può rispondere a questo messaggio.

Nerd Nostalgia · {_site_url()}
{firma()}
"""
    html_body = f"""<html><body style="font-family:Arial,sans-serif; color:#3d2a5c; max-width:600px;">
  <p>Gentile {_h(nome)},</p>
  <p>abbiamo ricevuto il Suo <strong>recesso dall'ordine #{order.id}</strong>, inviato dal sito il {_h(quando_txt)}.</p>
  <p style="background:#fbf7f4; padding:10px 14px; border-radius:8px;">
    &laquo;Con la presente notifico il recesso dal contratto di vendita dei seguenti beni: {_h(articoli)}.
    Ordine n. {order.id} del {order.created_at:%d/%m/%Y}.&raquo;
  </p>
  <ul>
    <li>Rispedisca gli articoli entro 14 giorni da oggi all'indirizzo indicato nella pagina
      <a href="{_site_url()}/resi">Resi e diritto di recesso</a> (spese di restituzione a Suo carico).</li>
    <li>Le rimborseremo quanto pagato, spedizione standard compresa, entro 14 giorni da oggi, con lo
      stesso metodo di pagamento. Possiamo attendere di ricevere gli articoli, o la prova della
      spedizione, prima del rimborso.</li>
  </ul>
  <p>Per qualsiasi domanda può rispondere a questo messaggio.</p>
  <p style="color:#666; font-size:0.9em;">Nerd Nostalgia · <a href="{_site_url()}">{_site_url()}</a><br>{_h(firma())}</p>
</body></html>"""
    return send_email(
        to=order.buyer_email,
        critica=True,  # conferma di un atto con effetti legali
        subject=f"Recesso ricevuto — ordine #{order.id}",
        text_body=text_body,
        html_body=html_body,
        reply_to=_config()["to_admin"],
    )


def send_shipping_notice(order) -> bool:
    """Avvisa il compratore che il pacco e' partito, col codice per seguirlo.

    E' il motivo per cui il tracking e' obbligatorio prima di marcare
    SPEDITO: senza codice questa email non avrebbe nulla da dire, e il
    compratore resterebbe ad aspettare senza sapere dov'e' il pacco.
    """
    cfg = _config()
    saluto = _saluto(order.buyer_name)
    corriere = (order.tracking_carrier or "").strip()
    codice = (order.tracking_code or "").strip()
    link = (order.tracking_url or "").strip()

    dove = (
        f"al locker InPost {order.inpost_point_name or ''} "
        f"(codice {order.inpost_point_id})".strip()
        if order.inpost_point_id
        else f"all'indirizzo da Lei indicato: {order.ship_street}, "
             f"{order.ship_postal_code} {order.ship_city}"
    )

    text_body = f"""{saluto}

Le comunichiamo che il Suo ordine #{order.id} è stato spedito.

Codice di tracciamento: {codice}
{f"Corriere: {corriere}" if corriere else ""}
{f"Segui la spedizione: {link}" if link else ""}

La consegna è prevista {dove}.

Qualora il tracciamento non registrasse aggiornamenti per alcuni giorni,
La invitiamo a rispondere a questo messaggio: provvederemo noi alle
verifiche con il corriere.

Cordiali saluti
Nerd Nostalgia
{_site_url()}
"""

    html_body = f"""<html><body style="font-family: sans-serif; max-width: 640px; margin: auto; color:#3d2a5c;">
  <h2 style="color: #e879a8;">📦 Spedizione dell&apos;ordine #{order.id}</h2>
  <p>{_h(saluto)}</p>
  <p>Le comunichiamo che il Suo ordine è stato spedito.</p>

  <p style="background:#e0f5ec; border-left:3px solid #7dd1b8; padding:12px 16px; border-radius:8px;">
    <span style="color:#888; font-size:0.85em;">Codice di tracciamento</span><br>
    <strong style="font-size:1.2em; letter-spacing:0.5px;">{_h(codice)}</strong>
    {f'<br><span style="color:#888; font-size:0.9em;">Corriere: {_h(corriere)}</span>' if corriere else ''}
  </p>
  {f'''<p style="margin:16px 0;">
    <a href="{_h(link)}" style="display:inline-block; background:#7dd1b8; color:#15322a; padding:12px 22px; border-radius:999px; text-decoration:none; font-weight:bold;">
      Segui la spedizione →
    </a>
  </p>''' if link else ''}

  <p>La consegna è prevista {_h(dove)}.</p>

  <p style="margin-top:20px;">
    Qualora il tracciamento non registrasse aggiornamenti per alcuni giorni,
    La invitiamo a <strong>rispondere a questo messaggio</strong>:
    provvederemo noi alle verifiche con il corriere.
  </p>
  <p style="color:#888; font-size:0.9em;">
    Nerd Nostalgia · <a href="{_site_url()}">{_site_url()}</a>
  </p>
</body></html>"""

    return send_email(
        to=order.buyer_email,
        critica=True,  # il cliente aspetta il tracking del pacco pagato
        subject=f"Spedizione dell'ordine #{order.id} — tracciamento {codice}",
        text_body=text_body,
        html_body=html_body,
        reply_to=cfg["to_admin"],
    )


def send_tracking_correction(order) -> bool:
    """Il codice di tracciamento mandato era sbagliato: ci scusiamo e diamo
    quello nuovo (corriere e link, se ci sono)."""
    cfg = _config()
    saluto = _saluto(order.buyer_name)
    corriere = (order.tracking_carrier or "").strip()
    codice = (order.tracking_code or "").strip()
    link = (order.tracking_url or "").strip()

    text_body = f"""{saluto}

nella comunicazione di spedizione del Suo ordine #{order.id} c'è stato un
errore: il codice di tracciamento non era corretto. Ce ne scusiamo.

Il codice di tracciamento aggiornato è: {codice}
{f"Corriere: {corriere}" if corriere else ""}
{f"Segui la spedizione: {link}" if link else ""}

Per qualsiasi dubbio può rispondere direttamente a questo messaggio.

Cordiali saluti
Nerd Nostalgia
{_site_url()}
"""

    html_body = f"""<html><body style="font-family: sans-serif; max-width: 640px; margin: auto; color:#3d2a5c;">
  <h2 style="color: #e879a8;">📦 Tracciamento aggiornato · ordine #{order.id}</h2>
  <p>{_h(saluto)}</p>
  <p>nella comunicazione di spedizione del Suo ordine c&apos;è stato un errore: il codice di
     tracciamento non era corretto. Ce ne scusiamo.</p>

  <p style="background:#e0f5ec; border-left:3px solid #7dd1b8; padding:12px 16px; border-radius:8px;">
    <span style="color:#888; font-size:0.85em;">Codice di tracciamento aggiornato</span><br>
    <strong style="font-size:1.2em; letter-spacing:0.5px;">{_h(codice)}</strong>
    {f'<br><span style="color:#888; font-size:0.9em;">Corriere: {_h(corriere)}</span>' if corriere else ''}
  </p>
  {f'''<p style="margin:16px 0;">
    <a href="{_h(link)}" style="display:inline-block; background:#7dd1b8; color:#15322a; padding:12px 22px; border-radius:999px; text-decoration:none; font-weight:bold;">
      Segui la spedizione →
    </a>
  </p>''' if link else ''}

  <p>Per qualsiasi dubbio può <strong>rispondere direttamente a questo messaggio</strong>.</p>
  <p style="color:#888; font-size:0.9em;">
    Nerd Nostalgia · <a href="{_site_url()}">{_site_url()}</a>
  </p>
</body></html>"""

    return send_email(
        to=order.buyer_email,
        critica=True,  # il cliente deve poter seguire il pacco
        subject=f"Ordine #{order.id}: codice di tracciamento aggiornato — {codice}",
        text_body=text_body,
        html_body=html_body,
        reply_to=cfg["to_admin"],
    )


def send_welcome_email(user) -> bool:
    """Benvenuto a chi si registra.

    Serve anche da ricevuta del consenso promozionale: gli diciamo in chiaro
    cosa ha scelto e come cambiare idea, perche' un consenso che non si puo'
    revocare facilmente non e' valido.
    """
    cfg = _config()
    nome = (user.full_name or "").strip()
    saluto = _saluto(user.full_name)
    site = _site_url()

    if user.marketing_consent:
        promo_txt = (
            "Ha acconsentito a ricevere le comunicazioni promozionali: Le\n"
            "scriveremo in occasione di nuovi arrivi di particolare interesse.\n"
            "Può revocare il consenso in qualsiasi momento da questo indirizzo:\n"
            f"{site}/disiscriviti?t={user.unsubscribe_token or ''}"
        )
        promo_html = (
            f'<p style="background:#e6f3f7; border-radius:8px; padding:10px 14px; font-size:0.9em;">'
            f'Ha acconsentito a ricevere le comunicazioni promozionali: Le scriveremo '
            f'in occasione di nuovi arrivi di particolare interesse. '
            f'<a href="{site}/disiscriviti?t={_h(user.unsubscribe_token or "")}">Puo&apos; revocare il consenso in qualsiasi momento</a>.</p>'
        )
    else:
        promo_txt = (
            "Non riceverà comunicazioni promozionali: non ha prestato il\n"
            "relativo consenso. Può modificare questa scelta in qualsiasi\n"
            "momento dal Suo profilo."
        )
        promo_html = (
            '<p style="color:#888; font-size:0.9em;">Non ricevera&apos; comunicazioni '
            'promozionali: non ha prestato il relativo consenso. Puo&apos; modificare '
            'questa scelta in qualsiasi momento dal Suo profilo.</p>'
        )

    text_body = f"""{saluto}

Le confermiamo che la registrazione è andata a buon fine.

Dal Suo profilo può consultare gli ordini in corso, con il relativo
codice di tracciamento, e lo storico degli acquisti già conclusi.

Il Suo profilo: {site}/profilo

{promo_txt}

Cordiali saluti
Nerd Nostalgia
{site}
"""

    html_body = f"""<html><body style="font-family: sans-serif; max-width: 640px; margin: auto; color:#3d2a5c;">
  <h2 style="color: #e879a8;">Registrazione completata</h2>
  <p>{_h(saluto)}</p>
  <p>Le confermiamo che la registrazione è andata a buon fine. Dal Suo profilo
     può consultare gli <strong>ordini in corso</strong>, con il relativo codice
     di tracciamento, e lo storico degli acquisti già conclusi.</p>
  <p style="margin:18px 0;">
    <a href="{site}/profilo" style="display:inline-block; background:#e879a8; color:white; padding:12px 22px; border-radius:999px; text-decoration:none; font-weight:bold;">
      Vai al Suo profilo →
    </a>
  </p>
  {promo_html}
  <p style="color:#888; font-size:0.9em;">
    Nerd Nostalgia · <a href="{site}">{site}</a>
  </p>
</body></html>"""

    return send_email(
        to=user.email,
        subject="Registrazione completata — Nerd Nostalgia",
        text_body=text_body,
        html_body=html_body,
        reply_to=cfg["to_admin"],
    )


def link_ordine_cliente(order) -> str:
    """La pagina dell'ordine per il compratore (senza accesso: id + token)."""
    return f"{_site_url()}/ordine/{order.id}?t={getattr(order, 'public_token', '') or ''}"


def send_codice_regalo(order, codice: str, vantaggio: str, scade: Optional[str] = None,
                       messaggio: Optional[str] = None) -> bool:
    """Al cliente di un ordine: un codice sconto in regalo, monouso. Il
    `messaggio` (facoltativo) e' quello scritto nell'admin."""
    saluto = _saluto(order.buyer_name)
    site = _site_url()
    link_ordine = link_ordine_cliente(order)
    scadenza = f" Il codice è valido fino al {scade}." if scade else ""
    nota = (messaggio or "").strip()

    text_body = f"""{saluto}

grazie per il Suo acquisto da Nerd Nostalgia. Il Suo ordine: {link_ordine}
{nota + chr(10) + chr(10) if nota else ""}Per il prossimo ordine Le regaliamo un codice sconto:

    {codice}

Vale: {vantaggio}.{scadenza}
Lo inserisca al pagamento, nel campo «Hai un codice sconto?». Si può
usare una sola volta.

{site}

Se preferisce non ricevere comunicazioni come questa, basta rispondere a
questa email.

Cordiali saluti
Nerd Nostalgia
"""

    html_body = f"""<html><body style="font-family: sans-serif; max-width: 640px; margin: auto; color:#3d2a5c;">
  <h2 style="color: #e879a8;">Un regalo per il prossimo ordine</h2>
  <p>{_h(saluto)}</p>
  <p>grazie per il <a href="{_h(link_ordine)}" style="color:#e879a8;">Suo acquisto</a> da Nerd Nostalgia.</p>
  {f'<p>{_h(nota)}</p>' if nota else ''}
  <p>Per il prossimo ordine Le regaliamo un codice sconto:</p>
  <p style="margin:18px 0; text-align:center;">
    <span style="display:inline-block; font-family: monospace; font-size: 1.6em; letter-spacing: 0.2em; background:#fbf7f4; border:2px dashed #e879a8; border-radius:12px; padding:12px 22px; font-weight:bold;">{_h(codice)}</span>
  </p>
  <p>Vale: <strong>{_h(vantaggio)}</strong>.{_h(scadenza)}<br>
     Lo inserisca al pagamento, nel campo «Hai un codice sconto?». Si può usare una sola volta.</p>
  <p style="margin:18px 0;">
    <a href="{site}" style="display:inline-block; background:#e879a8; color:white; padding:12px 22px; border-radius:999px; text-decoration:none; font-weight:bold;">
      Vai al negozio →
    </a>
  </p>
  <p style="color:#888; font-size:0.85em;">
    Se preferisce non ricevere comunicazioni come questa, basta rispondere a questa email.<br>
    Nerd Nostalgia · <a href="{site}">{site}</a>
  </p>
</body></html>"""

    return send_email(
        to=order.buyer_email,
        subject="Un codice sconto per Lei da Nerd Nostalgia",
        text_body=text_body,
        html_body=html_body,
        reply_to=_config()["to_admin"],
    )


def _send_gift_card_confirmation(order) -> bool:
    """Conferma a chi ha comprato una gift card: niente pacco, il buono va
    per email (a lui o al destinatario, subito o nel giorno scelto)."""
    from utils.azienda import firma
    dati = order.gift_card or {}
    saluto = _saluto(order.buyer_name)
    importo = f"{Decimal(str(dati.get('valore') or 0)):.2f} €".replace(".", ",")
    a_chi = (f"a {dati.get('destinatario_nome') or dati['destinatario_email']} ({dati['destinatario_email']})"
             if dati.get("destinatario_email") else "a Lei, a questo indirizzo")
    quando = "oggi"
    if dati.get("invio_il") and not dati.get("inviata_il"):
        from datetime import date as _date
        quando = f"il {_date.fromisoformat(dati['invio_il']):%d/%m/%Y}"
    riga = f"La gift card da {importo} arriva per email {a_chi}, {quando}, con il codice da usare al pagamento."

    text_body = f"""{saluto}

La ringraziamo per il Suo acquisto: abbiamo ricevuto il pagamento
dell'ordine #{order.id}.

{riga}
Il buono vale un anno e si può spendere anche in più ordini.

Per qualsiasi necessità può rispondere direttamente a questo messaggio.

{firma()}

Cordiali saluti
Nerd Nostalgia
{_site_url()}
"""
    html_body = f"""<html><body style="font-family: sans-serif; max-width: 640px; margin: auto; color:#3d2a5c;">
  <h2 style="color: #e879a8;">Gift card: ordine #{order.id} pagato</h2>
  <p>{_h(saluto)}</p>
  <p>La ringraziamo per il Suo acquisto: abbiamo ricevuto il pagamento.</p>
  <p>{_h(riga)}<br>Il buono vale un anno e si può spendere anche in più ordini.</p>
  <p>Per qualsiasi necessita' puo' <strong>rispondere direttamente a questo messaggio</strong>.</p>
  <p style="color:#888; font-size:0.85em;">Nerd Nostalgia · <a href="{_site_url()}">{_site_url()}</a></p>
</body></html>"""
    return send_email(to=order.buyer_email, subject=f"Gift card Nerd Nostalgia — ordine #{order.id}",
                      text_body=text_body, html_body=html_body, reply_to=_config()["to_admin"])


def send_buono(to: str, nome: Optional[str], codice: str, valore, scade: Optional[str] = None,
               messaggio: Optional[str] = None, da: Optional[str] = None) -> bool:
    """Un buono (credito in euro): una gift card regalata da `da`, o il
    pagamento in buono delle carte che ci hanno venduto. Si spende anche in
    piu' ordini, finche' non finisce."""
    saluto = _saluto(nome) if nome else "Gentile cliente,"
    site = _site_url()
    importo = f"{Decimal(valore):.2f} €".replace(".", ",")
    scadenza = f" È valido fino al {scade}." if scade else ""
    nota = (messaggio or "").strip()
    titolo = f"{da} Le ha regalato una gift card" if da else "Il Suo buono Nerd Nostalgia"
    intro = (f"{da} Le ha regalato una gift card Nerd Nostalgia da {importo}." if da
             else f"ecco il Suo buono Nerd Nostalgia da {importo}.")

    text_body = f"""{saluto}

{intro}
{chr(10) + "«" + nota + "»" + chr(10) if nota else ""}
Il codice è:

    {codice}

Lo inserisca al pagamento, nel campo «Hai un codice sconto?»: vale sugli
articoli e si può usare in più ordini, finché non finisce.{scadenza}

{site}

Cordiali saluti
Nerd Nostalgia
"""

    html_body = f"""<html><body style="font-family: sans-serif; max-width: 640px; margin: auto; color:#3d2a5c;">
  <h2 style="color: #e879a8;">{_h(titolo)}</h2>
  <p>{_h(saluto)}</p>
  <p>{_h(intro)}</p>
  {f'<p style="font-style:italic; border-left:3px solid #e879a8; padding-left:12px;">{_h(nota)}</p>' if nota else ''}
  <p style="margin:18px 0; text-align:center;">
    <span style="display:inline-block; font-family: monospace; font-size: 1.6em; letter-spacing: 0.2em; background:#fbf7f4; border:2px dashed #e879a8; border-radius:12px; padding:12px 22px; font-weight:bold;">{_h(codice)}</span><br>
    <strong style="display:inline-block; margin-top:8px; font-size:1.2em;">{_h(importo)}</strong>
  </p>
  <p>Lo inserisca al pagamento, nel campo «Hai un codice sconto?»: vale sugli articoli e si può usare
     in più ordini, finché non finisce.{_h(scadenza)}</p>
  <p style="margin:18px 0;">
    <a href="{site}" style="display:inline-block; background:#e879a8; color:white; padding:12px 22px; border-radius:999px; text-decoration:none; font-weight:bold;">
      Vai al negozio →
    </a>
  </p>
  <p style="color:#888; font-size:0.85em;">Nerd Nostalgia · <a href="{site}">{site}</a></p>
</body></html>"""

    return send_email(
        to=to,
        subject=titolo if da else f"Il Suo buono da {importo} — Nerd Nostalgia",
        text_body=text_body,
        html_body=html_body,
        reply_to=_config()["to_admin"],
    )


def send_review_invite(order) -> bool:
    """Invita a recensire, quando l'ordine viene chiuso.

    Il link porta (id + token) dell'ordine: si recensisce anche senza
    account, e nessuno puo' scrivere senza avere comprato davvero.

    Lo diciamo esplicitamente che e' facoltativo: una richiesta di
    recensione che sembra un obbligo infastidisce e basta.
    """
    cfg = _config()
    saluto = _saluto(order.buyer_name)
    site = _site_url()
    link = f"{site}/recensione?order={order.id}&t={order.public_token or ''}"
    instagram = _instagram(order)

    text_body = f"""{saluto}

Le comunichiamo che l'ordine #{order.id} risulta consegnato e concluso.
Ci auguriamo che sia stato tutto di Suo gradimento.

Se desidera, può lasciare una recensione sull'acquisto: sono sufficienti
poche righe, e il Suo giudizio è di grande aiuto a chi valuta di
acquistare da un piccolo negozio.

{link}

La recensione è del tutto facoltativa e non Le invieremo ulteriori
solleciti in merito.
{_invito_instagram_testo(instagram)}
Cordiali saluti
Nerd Nostalgia
{site}
"""

    html_body = f"""<html><body style="font-family: sans-serif; max-width: 640px; margin: auto; color:#3d2a5c;">
  <h2 style="color: #e879a8;">Ordine #{order.id} concluso</h2>
  <p>{_h(saluto)}</p>
  <p>Le comunichiamo che l&apos;ordine risulta consegnato e concluso. Ci
     auguriamo che sia stato tutto di Suo gradimento.</p>
  <p>Se desidera, può <strong>lasciare una recensione</strong> sull&apos;acquisto:
     sono sufficienti poche righe, e il Suo giudizio è di grande aiuto a chi
     valuta di acquistare da un piccolo negozio.</p>
  <p style="margin:18px 0;">
    <a href="{_h(link)}" style="display:inline-block; background:#e879a8; color:white; padding:12px 22px; border-radius:999px; text-decoration:none; font-weight:bold;">
      Lascia una recensione →
    </a>
  </p>
  <p style="color:#888; font-size:0.9em;">
    La recensione è del tutto facoltativa e non Le invieremo ulteriori
    solleciti in merito.
  </p>
  {_invito_instagram_html(instagram)}
  <p style="color:#888; font-size:0.9em;">
    Nerd Nostalgia · <a href="{site}">{site}</a>
  </p>
</body></html>"""

    return send_email(
        to=order.buyer_email,
        subject=f"Ordine #{order.id} concluso — richiesta di recensione",
        text_body=text_body,
        html_body=html_body,
        reply_to=cfg["to_admin"],
    )


def send_password_reset(user, token: str) -> bool:
    """Link per reimpostare la password.

    Niente password dentro l'email, nemmeno temporanea: una password
    scritta in chiaro resta leggibile per sempre in una casella di posta,
    e chi legge quella casella entra nell'account anche fra due anni. Il
    link invece smette di funzionare dopo un'ora.
    """
    cfg = _config()
    saluto = _saluto(user.full_name)
    site = _site_url()
    link = f"{site}/reimposta-password?t={token}"

    text_body = f"""{saluto}

abbiamo ricevuto una richiesta di reimpostazione della password per il Suo
profilo su Nerd Nostalgia. Può sceglierne una nuova dal seguente indirizzo:

{link}

Il collegamento è valido per un'ora e per un solo utilizzo.

Se non è stata Lei a inoltrare la richiesta, può ignorare questo
messaggio: senza accedere al collegamento la password attuale resta
invariata.

Cordiali saluti
Nerd Nostalgia
{site}
"""

    html_body = f"""<html><body style="font-family: sans-serif; max-width: 640px; margin: auto; color:#3d2a5c;">
  <p>{_h(saluto)}</p>
  <p>
    abbiamo ricevuto una richiesta di reimpostazione della password per il Suo
    profilo su <strong>Nerd Nostalgia</strong>. Può sceglierne una nuova dal
    pulsante qui sotto:
  </p>
  <p style="text-align:center; margin:28px 0;">
    <a href="{_h(link)}" style="display:inline-block; background:#a890d8; color:white; padding:12px 26px; border-radius:999px; text-decoration:none; font-weight:bold;">Scegli una nuova password</a>
  </p>
  <p style="font-size:0.9em; color:#6b5b8a;">
    Il collegamento è valido per <strong>un&apos;ora</strong> e per un solo
    utilizzo.
  </p>
  <p style="font-size:0.9em; color:#6b5b8a;">
    Se non è stata Lei a inoltrare la richiesta, può ignorare questo
    messaggio: senza accedere al collegamento la password attuale resta
    invariata.
  </p>
  <hr style="border:none; border-top:1px solid #efe9fa; margin:24px 0;">
  <p style="font-size:0.85em; color:#9b8db8;">
    Nerd Nostalgia — <a href="{site}" style="color:#a890d8;">{site}</a>
  </p>
</body></html>"""

    return send_email(
        to=user.email,
        subject="Reimpostazione della password — Nerd Nostalgia",
        text_body=text_body,
        html_body=html_body,
        reply_to=cfg["to_admin"],
    )
