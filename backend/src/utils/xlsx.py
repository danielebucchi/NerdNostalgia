"""
Un file Excel (.xlsx) semplice, senza librerie: un foglio, l'intestazione in
grassetto, le date come date e gli importi in euro (Excel li somma e li
ordina come numeri, non come testo).

Un .xlsx e' uno zip di pochi XML: qui si scrivono solo quelli che servono.
"""
import io
import zipfile
from datetime import date
from decimal import Decimal
from typing import Iterable, List, Optional, Sequence
from xml.sax.saxutils import escape

# Stili (indice in cellXfs): 0 normale, 1 intestazione, 2 data, 3 euro, 4 totale in euro
NORMALE, INTESTAZIONE, DATA, EURO, TOTALE = range(5)

_STILI = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<styleSheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">
<numFmts count="2"><numFmt numFmtId="164" formatCode="dd/mm/yyyy"/><numFmt numFmtId="165" formatCode="#,##0.00\\ &quot;€&quot;"/></numFmts>
<fonts count="2"><font><sz val="11"/><name val="Calibri"/></font><font><b/><sz val="11"/><name val="Calibri"/></font></fonts>
<fills count="2"><fill><patternFill patternType="none"/></fill><fill><patternFill patternType="gray125"/></fill></fills>
<borders count="1"><border><left/><right/><top/><bottom/><diagonal/></border></borders>
<cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs>
<cellXfs count="5">
<xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0"/>
<xf numFmtId="0" fontId="1" fillId="0" borderId="0" xfId="0" applyFont="1"/>
<xf numFmtId="164" fontId="0" fillId="0" borderId="0" xfId="0" applyNumberFormat="1"/>
<xf numFmtId="165" fontId="0" fillId="0" borderId="0" xfId="0" applyNumberFormat="1"/>
<xf numFmtId="165" fontId="1" fillId="0" borderId="0" xfId="0" applyNumberFormat="1" applyFont="1"/>
</cellXfs>
</styleSheet>"""

_EPOCA = date(1899, 12, 30)


def _colonna(i: int) -> str:
    nome = ""
    i += 1
    while i:
        i, r = divmod(i - 1, 26)
        nome = chr(65 + r) + nome
    return nome


def _cella(rif: str, valore, stile: int) -> str:
    if valore is None or valore == "":
        return f'<c r="{rif}" s="{stile}"/>'
    if isinstance(valore, date):
        return f'<c r="{rif}" s="{stile or DATA}"><v>{(valore - _EPOCA).days}</v></c>'
    if isinstance(valore, (int, float, Decimal)) and not isinstance(valore, bool):
        return f'<c r="{rif}" s="{stile}"><v>{valore}</v></c>'
    testo = escape(str(valore))
    return f'<c r="{rif}" s="{stile}" t="inlineStr"><is><t xml:space="preserve">{testo}</t></is></c>'


def crea(foglio: str, intestazione: Sequence[str], righe: Iterable[Sequence],
         stili: Optional[Sequence[int]] = None, larghezze: Optional[Sequence[int]] = None,
         totale: Optional[Sequence] = None) -> bytes:
    """Il file .xlsx: `stili` per colonna (NORMALE, DATA, EURO), `totale`
    una riga finale in grassetto (None nelle colonne senza totale)."""
    stili = list(stili or [NORMALE] * len(intestazione))
    xml: List[str] = []
    n = 1
    xml.append(f'<row r="{n}">' + "".join(
        _cella(f"{_colonna(i)}{n}", t, INTESTAZIONE) for i, t in enumerate(intestazione)) + "</row>")
    for riga in righe:
        n += 1
        xml.append(f'<row r="{n}">' + "".join(
            _cella(f"{_colonna(i)}{n}", v, stili[i] if i < len(stili) else NORMALE)
            for i, v in enumerate(riga)) + "</row>")
    if totale is not None:
        n += 1
        xml.append(f'<row r="{n}">' + "".join(
            _cella(f"{_colonna(i)}{n}", v, TOTALE if isinstance(v, (int, float, Decimal)) else INTESTAZIONE)
            for i, v in enumerate(totale)) + "</row>")
    colonne = ""
    if larghezze:
        colonne = "<cols>" + "".join(
            f'<col min="{i + 1}" max="{i + 1}" width="{w}" customWidth="1"/>' for i, w in enumerate(larghezze)) + "</cols>"
    foglio_xml = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                  '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
                  '<sheetViews><sheetView workbookViewId="0"><pane ySplit="1" topLeftCell="A2" state="frozen"/>'
                  '</sheetView></sheetViews>'
                  f'{colonne}<sheetData>{"".join(xml)}</sheetData></worksheet>')
    nome = escape(foglio[:31])
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml",
                   '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                   '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
                   '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
                   '<Default Extension="xml" ContentType="application/xml"/>'
                   '<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
                   '<Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
                   '<Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/>'
                   '</Types>')
        z.writestr("_rels/.rels",
                   '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                   '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                   '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/>'
                   '</Relationships>')
        z.writestr("xl/workbook.xml",
                   '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                   '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
                   'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
                   f'<sheets><sheet name="{nome}" sheetId="1" r:id="rId1"/></sheets></workbook>')
        z.writestr("xl/_rels/workbook.xml.rels",
                   '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                   '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                   '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet1.xml"/>'
                   '<Relationship Id="rId2" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/>'
                   '</Relationships>')
        z.writestr("xl/styles.xml", _STILI)
        z.writestr("xl/worksheets/sheet1.xml", foglio_xml)
    return buf.getvalue()
