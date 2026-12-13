"""Ondata 4 (sicurezza): leggere un XML che arriva da fuori (fatture dei fornitori, estratti conto, file Excel) senza XXE
né "billion laughs".

Prima si cercava "<!DOCTYPE" nei primi 200.000 byte del file: un file in UTF-16 (dove ogni lettera ha uno zero accanto)
o con 300 KB di commento prima del DOCTYPE passava il controllo e arrivava al parser con le sue entità. Una fattura
elettronica, un estratto CAMT o un foglio Excel non hanno MAI un DOCTYPE né entità: qui il file si legge una prima volta
con expat (qualsiasi codifica) e ci si ferma alla prima dichiarazione di DOCTYPE o di entità, prima di costruire l'albero.
"""
from __future__ import annotations

import xml.etree.ElementTree as ET
from xml.parsers import expat

XML_MAX = 25 * 1024 * 1024


class XMLNonAmmesso(ET.ParseError):
    """Il file ha DOCTYPE/entità (mai in una fattura o in un estratto conto) o è troppo grande. È anche un ParseError:
    chi già gestiva "XML rovinato" lo rifiuta senza cambiare nulla."""


def _ferma(*_a, **_k):
    raise XMLNonAmmesso("il file contiene dichiarazioni non ammesse (DOCTYPE o entità)")


def controlla(dati) -> bytes:
    """I byte del file se non c'è nessun DOCTYPE/entità; XMLNonAmmesso altrimenti; ET.ParseError se è rovinato."""
    if isinstance(dati, str):
        dati = dati.encode("utf-8")
    dati = bytes(dati or b"")
    if len(dati) > XML_MAX:
        raise XMLNonAmmesso("il file XML è troppo grande")
    p = expat.ParserCreate()
    p.StartDoctypeDeclHandler = _ferma
    p.EntityDeclHandler = _ferma
    p.UnparsedEntityDeclHandler = _ferma
    p.ExternalEntityRefHandler = _ferma
    try:
        p.SetParamEntityParsing(expat.XML_PARAM_ENTITY_PARSING_NEVER)
    except AttributeError:          # pragma: no cover
        pass
    try:
        p.Parse(dati, True)
    except expat.ExpatError as e:
        raise ET.ParseError(str(e)) from None
    return dati


def fromstring(dati):
    """Come xml.etree.ElementTree.fromstring, ma rifiuta DOCTYPE ed entità (XMLNonAmmesso) in qualsiasi codifica."""
    return ET.fromstring(controlla(dati))
