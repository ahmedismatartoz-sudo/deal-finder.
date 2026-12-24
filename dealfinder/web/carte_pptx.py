"""23/12 carte: una presentazione PowerPoint vera (.pptx), scritta con la sola libreria standard come gli Excel e i Word di
studio_chat (python-pptx non è tra le dipendenze del server). Titoli e testi sono segnaposto veri: si modificano in
PowerPoint, Keynote e Google Presentazioni. Le auto vengono dallo stock con la foto e i dati di adesso.
"""
from __future__ import annotations

import copy
import io
import re
import zipfile

from . import carte_modelli as CM
from . import studio_dati as D

POLLICE = 914400
W, H = 13.333, 7.5
INK, GRIGIO, FILO, FONDO, ACCENTO = "1B2430", "5B6573", "CFD5DD", "F4F6F8", "C41E2A"
MASSIMO = 40
NS = ('xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" '
      'xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main"')
TESTA = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
REL = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"


def _x(s) -> str:
    from .studio_chat import _xml_ok
    return _xml_ok(s)


def _e(v) -> int:
    return int(round(v * POLLICE))


def _corsa(t, size: int, colore: str, forte: bool = False) -> str:
    out = []
    for i, p in enumerate(re.split(r"\*\*(.+?)\*\*", str(t))):
        if p:
            b = ' b="1"' if forte or i % 2 else ' b="0"'
            out.append(f'<a:r><a:rPr lang="it-IT" sz="{size * 100}"{b} dirty="0"><a:solidFill><a:srgbClr val="{colore}"/></a:solidFill><a:latin typeface="+mn-lt"/></a:rPr><a:t>{_x(p)}</a:t></a:r>')
    return "".join(out)


def _par(t, size: int, colore: str = INK, forte: bool = False, algn: str = "l", punto: bool = False, dopo: int = 0) -> str:
    bu = (f'<a:buClr><a:srgbClr val="{ACCENTO}"/></a:buClr><a:buFont typeface="Arial"/><a:buChar char="&#8226;"/>' if punto else "<a:buNone/>")
    ind = ' marL="285750" indent="-285750"' if punto else ' marL="0" indent="0"'
    return (f'<a:p><a:pPr algn="{algn}"{ind}><a:lnSpc><a:spcPct val="100000"/></a:lnSpc><a:spcBef><a:spcPts val="0"/></a:spcBef><a:spcAft><a:spcPts val="{dopo * 100}"/></a:spcAft>'
            f'{bu}</a:pPr>{_corsa(t, size, colore, forte)}</a:p>')


class _Slide:
    def __init__(self, layout: int = 2, sfondo: str | None = None):
        self.layout, self.sfondo, self.forme, self.media, self.n = layout, sfondo, [], [], 1

    def _id(self) -> int:
        self.n += 1
        return self.n

    def testo(self, x, y, w, h, paragrafi: str, nome: str, ph: str = "", ancora: str = "t", fondo: str | None = None) -> None:
        i = self._id()
        fill = f'<a:solidFill><a:srgbClr val="{fondo}"/></a:solidFill>' if fondo else "<a:noFill/>"
        tipo = f"<p:cNvSpPr>{'<a:spLocks noGrp=' + chr(34) + '1' + chr(34) + '/>' if ph else ''}</p:cNvSpPr>" if ph else '<p:cNvSpPr txBox="1"/>'
        self.forme.append(
            f'<p:sp><p:nvSpPr><p:cNvPr id="{i}" name="{_x(nome)}"/>{tipo}<p:nvPr>{ph}</p:nvPr></p:nvSpPr>'
            f'<p:spPr><a:xfrm><a:off x="{_e(x)}" y="{_e(y)}"/><a:ext cx="{_e(w)}" cy="{_e(h)}"/></a:xfrm><a:prstGeom prst="rect"><a:avLst/></a:prstGeom>{fill}</p:spPr>'
            f'<p:txBody><a:bodyPr wrap="square" lIns="0" tIns="0" rIns="0" bIns="0" anchor="{ancora}"><a:normAutofit/></a:bodyPr><a:lstStyle/>{paragrafi}</p:txBody></p:sp>')

    def rett(self, x, y, w, h, colore: str) -> None:
        i = self._id()
        self.forme.append(
            f'<p:sp><p:nvSpPr><p:cNvPr id="{i}" name="Sfondo {i}"/><p:cNvSpPr/><p:nvPr/></p:nvSpPr><p:spPr><a:xfrm><a:off x="{_e(x)}" y="{_e(y)}"/>'
            f'<a:ext cx="{_e(w)}" cy="{_e(h)}"/></a:xfrm><a:prstGeom prst="rect"><a:avLst/></a:prstGeom><a:solidFill><a:srgbClr val="{colore}"/></a:solidFill>'
            '<a:ln><a:noFill/></a:ln></p:spPr><p:txBody><a:bodyPr/><a:lstStyle/><a:p><a:endParaRPr lang="it-IT"/></a:p></p:txBody></p:sp>')

    def foto(self, jpg: bytes, lati: tuple[int, int], x, y, w, h, descrizione: str) -> None:
        """La foto riempie il riquadro: si taglia ai bordi, mai deformata."""
        i = self._id()
        self.media.append(jpg)
        r_foto, r_box = lati[0] / lati[1], w / h
        lr = tb = 0
        if r_foto > r_box:
            lr = int(round((1 - r_box / r_foto) / 2 * 100000))
        else:
            tb = int(round((1 - r_foto / r_box) / 2 * 100000))
        self.forme.append(
            f'<p:pic><p:nvPicPr><p:cNvPr id="{i}" name="Foto {i}" descr="{_x(descrizione)}"/><p:cNvPicPr><a:picLocks noChangeAspect="1"/></p:cNvPicPr><p:nvPr/></p:nvPicPr>'
            f'<p:blipFill><a:blip r:embed="rIdM{len(self.media)}"/><a:srcRect l="{lr}" t="{tb}" r="{lr}" b="{tb}"/><a:stretch><a:fillRect/></a:stretch></p:blipFill>'
            f'<p:spPr><a:xfrm><a:off x="{_e(x)}" y="{_e(y)}"/><a:ext cx="{_e(w)}" cy="{_e(h)}"/></a:xfrm><a:prstGeom prst="rect"><a:avLst/></a:prstGeom></p:spPr></p:pic>')

    def tabella(self, x, y, w, righe: list[list[str]], size: int, alta: float) -> None:
        i = self._id()
        n = max(len(r) for r in righe)
        lung = [max(len(str(r[j])) if j < len(r) else 0 for r in righe) + 4 for j in range(n)]
        cw = [w * v / sum(lung) for v in lung]
        numeri = [all(re.fullmatch(r"[-€\s\d.,%+]+", str(r[j])) for r in righe[1:] if j < len(r) and str(r[j]).strip()) and len(righe) > 1 for j in range(n)]

        def cella(t, k, j):
            bordo = "".join(f'<a:{b} w="0"><a:noFill/></a:{b}>' for b in ("lnL", "lnR", "lnT")) + (
                f'<a:lnB w="{12700 if k == 0 else 6350}"><a:solidFill><a:srgbClr val="{INK if k == 0 else FILO}"/></a:solidFill></a:lnB>')
            return (f'<a:tc><a:txBody><a:bodyPr/><a:lstStyle/>{_par(t, size, INK, k == 0, "r" if numeri[j] else "l")}</a:txBody>'
                    f'<a:tcPr marL="72000" marR="72000" marT="50000" marB="50000" anchor="ctr">{bordo}<a:noFill/></a:tcPr></a:tc>')
        tr = "".join(f'<a:tr h="{_e(alta)}">' + "".join(cella(r[j] if j < len(r) else "", k, j) for j in range(n)) + "</a:tr>" for k, r in enumerate(righe))
        self.forme.append(
            f'<p:graphicFrame><p:nvGraphicFramePr><p:cNvPr id="{i}" name="Tabella {i}"/><p:cNvGraphicFramePr><a:graphicFrameLocks noGrp="1"/></p:cNvGraphicFramePr><p:nvPr/></p:nvGraphicFramePr>'
            f'<p:xfrm><a:off x="{_e(x)}" y="{_e(y)}"/><a:ext cx="{_e(w)}" cy="{_e(alta * len(righe))}"/></p:xfrm><a:graphic><a:graphicData uri="http://schemas.openxmlformats.org/drawingml/2006/table">'
            f'<a:tbl><a:tblPr firstRow="1"/><a:tblGrid>{"".join(f"<a:gridCol w={chr(34)}{_e(c)}{chr(34)}/>" for c in cw)}</a:tblGrid>{tr}</a:tbl></a:graphicData></a:graphic></p:graphicFrame>')

    def xml(self) -> str:
        bg = f'<p:bg><p:bgPr><a:solidFill><a:srgbClr val="{self.sfondo}"/></a:solidFill><a:effectLst/></p:bgPr></p:bg>' if self.sfondo else ""
        return f'{TESTA}<p:sld {NS}><p:cSld>{bg}<p:spTree>{_VUOTO}{"".join(self.forme)}</p:spTree></p:cSld><p:clrMapOvr><a:masterClrMapping/></p:clrMapOvr></p:sld>'


_VUOTO = ('<p:nvGrpSpPr><p:cNvPr id="1" name=""/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr><p:grpSpPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="0" cy="0"/>'
          '<a:chOff x="0" y="0"/><a:chExt cx="0" cy="0"/></a:xfrm></p:grpSpPr>')
_TIT, _CORPO = '<p:ph type="title"/>', '<p:ph type="body" idx="1"/>'


def _titolo(s: _Slide, t: str, w: float = 11.7) -> None:
    s.testo(0.8, 0.6, w, 0.95, _par(t, 30 if len(t) <= 60 else 25, INK, True), "Titolo", _TIT, "b")


def _punti(s: _Slide, x, y, w, h, punti: list[str]) -> None:
    lung = sum(len(p) for p in punti)
    size = 22 if len(punti) <= 5 and lung <= 330 else 19 if lung <= 560 else 16
    s.testo(x, y, w, h, "".join(_par(p, size, punto=True, dopo=10 if size > 16 else 7) for p in punti), "Contenuto", _CORPO)


# ================================================================== contenuti
def _pulisci(conn, did: int, spec: dict) -> dict:
    """Solo i tipi che conosco, testi corti, dati dell'auto letti adesso dallo stock (mai quelli scritti dal modello)."""
    out = []
    for x in (spec.get("diapositive") or [])[:MASSIMO + 1]:
        if not isinstance(x, dict):
            continue
        tipo = str(x.get("tipo") or ("auto" if x.get("auto_id") else "numeri" if x.get("numeri") else "tabella" if x.get("righe") else "punti" if x.get("punti")
                                     else "testo")).lower()
        y = {"tipo": tipo, "titolo": D.testo(x.get("titolo"), 110) or ""}
        if tipo == "auto":
            g = D._auto_salone(conn, did, {"id": x.get("auto_id") or x.get("id")} if x.get("auto_id") or x.get("id") else {"testo": x.get("testo") or x.get("titolo")})
            y["auto_id"] = g["id"]
            y["punti"] = [D.testo(p, 160) for p in (x.get("punti") or [])[:4] if D.testo(p, 160)]
        elif tipo == "numeri":
            y["numeri"] = [{"valore": D.testo(n.get("valore"), 24) or "", "etichetta": D.testo(n.get("etichetta"), 70) or ""}
                           for n in (x.get("numeri") or [])[:4] if isinstance(n, dict) and n.get("valore") not in (None, "")]
            if not y["numeri"]:
                raise D.Errore("in una diapositiva di numeri manca almeno un numero")
        elif tipo == "tabella":
            y["righe"] = [[D.testo(v, 80) or "" if isinstance(v, str) else "" if v is None else _numero(v) for v in r[:8]] for r in (x.get("righe") or [])[:60] if isinstance(r, list)]
            if len(y["righe"]) < 2:
                raise D.Errore("in una diapositiva con la tabella mancano le righe")
        elif tipo == "testo":
            y["testo"] = D.testo(x.get("testo"), 1200) or ""
        else:
            y["tipo"] = "punti"
            y["punti"] = [D.testo(p, 220) for p in (x.get("punti") or [])[:14] if D.testo(p, 220)]
        if not (y["titolo"] or y.get("punti") or y.get("testo") or tipo in ("auto", "numeri", "tabella")):
            continue
        out.append(y)
    if len(out) > MASSIMO:
        raise D.Errore(f"troppe diapositive: al massimo {MASSIMO}")
    if not out:
        raise D.Errore("cosa ci metto nella presentazione? dimmi almeno gli argomenti")
    return {"titolo": D.testo(spec.get("titolo"), 90) or "Presentazione", "sottotitolo": D.testo(spec.get("sottotitolo"), 160) or "", "diapositive": out}


def _numero(v) -> str:
    if isinstance(v, bool):
        return "sì" if v else "no"
    if isinstance(v, float) and not v.is_integer():
        return f"{v:,.2f}".replace(",", "_").replace(".", ",").replace("_", ".")
    if isinstance(v, (int, float)):
        return f"{int(v):,}".replace(",", ".") if abs(v) >= 10000 else str(int(v))      # 2021 resta un anno
    return str(v)


def cambia(spec: dict, cambi: list) -> dict:
    """«Correggi la 3»: solo quella diapositiva (la 1 è la copertina)."""
    spec = copy.deepcopy(spec)
    n = len(spec["diapositive"])
    togli = []
    for c in cambi if isinstance(cambi, list) else []:
        if not isinstance(c, dict):
            continue
        k = D.intero(c.get("numero"), "numero della diapositiva", 1, n + 2)
        nuovo = {x: v for x, v in c.items() if x not in ("numero", "togli")}
        if k == 1:
            spec.update({x: nuovo[x] for x in ("titolo", "sottotitolo") if nuovo.get(x)})
        elif c.get("togli"):
            togli.append(k - 2)
        elif k == n + 2:
            spec["diapositive"].append(nuovo)
        else:
            if not k or k > n + 1:
                raise D.Errore(f"la presentazione ha {n + 1} diapositive")
            vecchia = spec["diapositive"][k - 2]
            spec["diapositive"][k - 2] = {**({} if nuovo.get("tipo") and nuovo["tipo"] != vecchia["tipo"] else vecchia), **nuovo}
    spec["diapositive"] = [x for i, x in enumerate(spec["diapositive"]) if i not in togli]
    return spec


def _foto(conn, did: int, auto_id: int) -> tuple[bytes, tuple[int, int]] | None:
    from PIL import Image
    from .studio_portali import _foto_bytes
    try:
        tutte = _foto_bytes(conn, did, auto_id)
    except Exception:
        conn.rollback()
        return None
    for raw in tutte[:1]:
        try:
            im = Image.open(io.BytesIO(bytes(raw))).convert("RGB")
            im.thumbnail((1600, 1600))
            b = io.BytesIO()
            im.save(b, "JPEG", quality=84, optimize=True)
            return b.getvalue(), im.size
        except Exception:
            return None
    return None


def _slide_auto(conn, did: int, x: dict, note: list) -> _Slide:
    g = D._auto_salone(conn, did, {"id": x["auto_id"]})
    s = _Slide()
    nome = CM.veicolo({"marca": g.get("marca"), "modello": g.get("modello")})
    f = _foto(conn, did, g["id"])
    dati = [("Anno", str(g["anno"]) if g.get("anno") else ""), ("Chilometri", CM.km_it(g["km"]) if g.get("km") not in (None, "") else ""),
            ("Carburante", str(g.get("carburante") or "").capitalize()), ("Cambio", str(g.get("cambio") or "").capitalize()),
            ("Potenza", f"{g['potenza_kw']} kW ({round(g['potenza_kw'] * 1.35962)} CV)" if g.get("potenza_kw") else ""), ("Colore", str(g.get("colore") or "").capitalize())]
    dati = [d for d in dati if d[1]]
    x0, w0 = (7.75, 4.8) if f else (0.8, 11.7)
    if f:
        s.foto(f[0], f[1], 0, 0, 7.1, H, nome)
    else:
        note.append(f"la {nome} non ha foto nello stock")
    s.testo(x0, 0.75, w0, 1.0, _par(x.get("titolo") or nome, 30 if len(x.get("titolo") or nome) <= 24 else 24, INK, True), "Titolo", _TIT, "b")
    if g.get("versione"):
        s.testo(x0, 1.85, w0, 0.6, _par(g["versione"], 15, GRIGIO), "Versione")
    righe = "".join(_par(f"{k}  **{v}**", 17, INK, dopo=8) for k, v in dati) + "".join(_par(p, 15, GRIGIO, dopo=5) for p in x.get("punti") or [])
    s.testo(x0, 2.65, w0, 3.2, righe or _par("", 16), "Dati", _CORPO)
    if g.get("prezzo"):
        s.testo(x0, 5.95, w0, 0.75, _par(f"{int(g['prezzo']):,} €".replace(",", "."), 32, ACCENTO, True), "Prezzo", ancora="b")
    return s


def crea(conn, did: int, spec: dict, salone: dict) -> tuple[bytes, dict, list[str]]:
    """-> (file .pptx, spec pulita da salvare, note da dire)."""
    spec = _pulisci(conn, did, spec)
    note: list[str] = []
    slides: list[_Slide] = []
    c = _Slide(1, INK)
    prima = next((x["auto_id"] for x in spec["diapositive"] if x["tipo"] == "auto"), None)
    f = _foto(conn, did, prima) if prima else None
    largo = 6.3 if f else 11.7
    if f:
        c.foto(f[0], f[1], 7.6, 0, W - 7.6, H, "Auto del salone")
    c.testo(0.8, 2.0, largo, 2.1, _par(spec["titolo"], 44 if len(spec["titolo"]) <= 28 else 36 if len(spec["titolo"]) <= 55 else 28, "FFFFFF", True), "Titolo",
            '<p:ph type="ctrTitle"/>', "b")
    if spec["sottotitolo"]:
        c.testo(0.8, 4.35, largo, 1.1, _par(spec["sottotitolo"], 20, "CFD5DD"), "Sottotitolo", '<p:ph type="subTitle" idx="1"/>')
    if salone.get("ragione_sociale"):
        c.testo(0.8, 6.55, largo, 0.4, _par(salone["ragione_sociale"], 14, "CFD5DD"), "Salone")
    slides.append(c)
    for x in spec["diapositive"]:
        if x["tipo"] == "auto":
            slides.append(_slide_auto(conn, did, x, note))
            continue
        pezzi = [x]
        if x["tipo"] == "tabella" and len(x["righe"]) > 11:                  # una tabella lunga continua nella diapositiva dopo
            t, r = x["righe"][0], x["righe"][1:]
            pezzi = [{**x, "righe": [t] + r[i:i + 10], "titolo": x["titolo"] + (" (segue)" if i else "")} for i in range(0, len(r), 10)]
        elif x["tipo"] == "punti" and len(x["punti"]) > 7:
            pezzi = [{**x, "punti": x["punti"][i:i + 7], "titolo": x["titolo"] + (" (segue)" if i else "")} for i in range(0, len(x["punti"]), 7)]
        for y in pezzi:
            s = _Slide()
            _titolo(s, y["titolo"])
            if y["tipo"] == "numeri":
                n = len(y["numeri"])
                w = (11.7 - 0.35 * (n - 1)) / n
                grande = min(min(48 if len(k["valore"]) <= 7 else 36 if len(k["valore"]) <= 11 else 26, int((w - 0.5) * 72 / max(1, len(k["valore"])) * 1.7))
                             for k in y["numeri"])                       # tutti uguali: si confrontano a colpo d'occhio
                for i, k in enumerate(y["numeri"]):
                    x0 = 0.8 + i * (w + 0.35)
                    s.rett(x0, 2.35, w, 2.9, FONDO)
                    s.testo(x0 + 0.25, 2.6, w - 0.5, 1.3, _par(k["valore"], grande, INK, True), f"Numero {i + 1}", ancora="b")
                    s.testo(x0 + 0.25, 4.05, w - 0.5, 1.05, _par(k["etichetta"], 16, GRIGIO), f"Etichetta {i + 1}")
            elif y["tipo"] == "tabella":
                m = len(y["righe"])
                s.tabella(0.8, 1.95, 11.7, y["righe"], 15 if m <= 9 and len(y["righe"][0]) <= 6 else 13, 0.44 if m <= 10 else 0.41)
            elif y["tipo"] == "testo":
                par = [p.strip() for p in y["testo"].split("\n") if p.strip()]
                s.testo(0.8, 1.95, 11.0, 4.4, "".join(_par(p, 20 if len(y["testo"]) <= 450 else 16, dopo=12) for p in par) or _par("", 18), "Contenuto", _CORPO)
            else:
                _punti(s, 0.8, 1.95, 11.2, 4.5, y["punti"] or [""])
            slides.append(s)
    for i, s in enumerate(slides[1:], 2):
        if not s.media:
            s.testo(0.8, 6.95, 9, 0.3, _par(salone.get("ragione_sociale") or spec["titolo"], 11, GRIGIO), "Piede")
        s.testo(11.7, 6.95, 0.85, 0.3, _par(str(i), 11, GRIGIO, algn="r"), "Numero di pagina")
    return _pacchetto(slides, spec["titolo"], salone.get("ragione_sociale") or ""), spec, list(dict.fromkeys(note))


# ================================================================== il pacchetto .pptx
def _segnaposto(i: int, nome: str, ph: str, x, y, w, h, size: int, testo: str) -> str:
    return (f'<p:sp><p:nvSpPr><p:cNvPr id="{i}" name="{nome}"/><p:cNvSpPr><a:spLocks noGrp="1"/></p:cNvSpPr><p:nvPr>{ph}</p:nvPr></p:nvSpPr><p:spPr><a:xfrm><a:off x="{_e(x)}" y="{_e(y)}"/>'
            f'<a:ext cx="{_e(w)}" cy="{_e(h)}"/></a:xfrm><a:prstGeom prst="rect"><a:avLst/></a:prstGeom></p:spPr><p:txBody><a:bodyPr lIns="0" tIns="0" rIns="0" bIns="0"/>'
            f'<a:lstStyle/><a:p><a:r><a:rPr lang="it-IT" sz="{size * 100}"/><a:t>{testo}</a:t></a:r></a:p></p:txBody></p:sp>')


def _livelli(tag: str, size: int, forte: bool, n: int) -> str:
    return f"<p:{tag}>" + "".join(
        f'<a:lvl{i}pPr marL="{(i - 1) * 285750}" indent="0" algn="l"><a:buNone/><a:defRPr sz="{max(12, size - (i - 1) * 2) * 100}" b="{int(forte)}"><a:solidFill><a:schemeClr val="tx1"/></a:solidFill>'
        f'<a:latin typeface="+mn-lt"/></a:defRPr></a:lvl{i}pPr>' for i in range(1, n + 1)) + f"</p:{tag}>"


def _pacchetto(slides: list[_Slide], titolo: str, autore: str) -> bytes:
    colori = {"dk1": INK, "lt1": "FFFFFF", "dk2": GRIGIO, "lt2": FONDO, "accent1": ACCENTO, "accent2": "2F5D8C", "accent3": "5B8C5A", "accent4": "C58B2A",
              "accent5": "6B5B95", "accent6": GRIGIO, "hlink": "2F5D8C", "folHlink": GRIGIO}
    fill = '<a:solidFill><a:schemeClr val="phClr"/></a:solidFill>'
    tema = (f'{TESTA}<a:theme xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" name="Salone"><a:themeElements><a:clrScheme name="Salone">'
            + "".join(f'<a:{k}><a:srgbClr val="{v}"/></a:{k}>' for k, v in colori.items())
            + '</a:clrScheme><a:fontScheme name="Salone"><a:majorFont><a:latin typeface="Calibri"/><a:ea typeface=""/><a:cs typeface=""/></a:majorFont><a:minorFont><a:latin typeface="Calibri"/>'
              '<a:ea typeface=""/><a:cs typeface=""/></a:minorFont></a:fontScheme><a:fmtScheme name="Salone"><a:fillStyleLst>' + fill * 3 + "</a:fillStyleLst><a:lnStyleLst>"
            + f'<a:ln w="6350">{fill}</a:ln>' * 3 + "</a:lnStyleLst><a:effectStyleLst>" + "<a:effectStyle><a:effectLst/></a:effectStyle>" * 3
            + "</a:effectStyleLst><a:bgFillStyleLst>" + fill * 3 + "</a:bgFillStyleLst></a:fmtScheme></a:themeElements></a:theme>")
    master = (f'{TESTA}<p:sldMaster {NS}><p:cSld><p:bg><p:bgPr><a:solidFill><a:schemeClr val="bg1"/></a:solidFill><a:effectLst/></p:bgPr></p:bg><p:spTree>{_VUOTO}'
              + _segnaposto(2, "Titolo", _TIT, 0.8, 0.6, 11.7, 0.95, 30, "Titolo") + _segnaposto(3, "Contenuto", _CORPO, 0.8, 1.95, 11.2, 4.5, 20, "Testo")
              + '</p:spTree></p:cSld><p:clrMap bg1="lt1" tx1="dk1" bg2="lt2" tx2="dk2" accent1="accent1" accent2="accent2" accent3="accent3" accent4="accent4" accent5="accent5" '
                'accent6="accent6" hlink="hlink" folHlink="folHlink"/><p:sldLayoutIdLst><p:sldLayoutId id="2147483649" r:id="rId1"/><p:sldLayoutId id="2147483650" r:id="rId2"/></p:sldLayoutIdLst>'
                f'<p:txStyles>{_livelli("titleStyle", 30, True, 1)}{_livelli("bodyStyle", 20, False, 5)}{_livelli("otherStyle", 18, False, 1)}</p:txStyles></p:sldMaster>')
    lay1 = (f'{TESTA}<p:sldLayout {NS} type="title" preserve="1"><p:cSld name="Copertina"><p:spTree>{_VUOTO}'
            + _segnaposto(2, "Titolo", '<p:ph type="ctrTitle"/>', 0.8, 2.0, 11.7, 2.1, 44, "Titolo")
            + _segnaposto(3, "Sottotitolo", '<p:ph type="subTitle" idx="1"/>', 0.8, 4.35, 11.7, 1.1, 20, "Sottotitolo")
            + '</p:spTree></p:cSld><p:clrMapOvr><a:masterClrMapping/></p:clrMapOvr></p:sldLayout>')
    lay2 = (f'{TESTA}<p:sldLayout {NS} type="obj" preserve="1"><p:cSld name="Titolo e contenuto"><p:spTree>{_VUOTO}'
            + _segnaposto(2, "Titolo", _TIT, 0.8, 0.6, 11.7, 0.95, 30, "Titolo") + _segnaposto(3, "Contenuto", _CORPO, 0.8, 1.95, 11.2, 4.5, 20, "Testo")
            + '</p:spTree></p:cSld><p:clrMapOvr><a:masterClrMapping/></p:clrMapOvr></p:sldLayout>')

    def rels(voci) -> str:
        return (f'{TESTA}<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                + "".join(f'<Relationship Id="{i}" Type="{t}" Target="{d}"/>' for i, t, d in voci) + "</Relationships>")
    n = len(slides)
    ct = "application/vnd.openxmlformats-officedocument.presentationml."
    tipi = [("/ppt/presentation.xml", ct + "presentation.main+xml"), ("/ppt/slideMasters/slideMaster1.xml", ct + "slideMaster+xml"),
            ("/ppt/slideLayouts/slideLayout1.xml", ct + "slideLayout+xml"), ("/ppt/slideLayouts/slideLayout2.xml", ct + "slideLayout+xml"),
            ("/ppt/theme/theme1.xml", "application/vnd.openxmlformats-officedocument.theme+xml"),
            ("/docProps/core.xml", "application/vnd.openxmlformats-package.core-properties+xml")] + [
        (f"/ppt/slides/slide{i}.xml", ct + "slide+xml") for i in range(1, n + 1)]
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml", f'{TESTA}<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" '
                   'ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/>'
                   '<Default Extension="jpeg" ContentType="image/jpeg"/>' + "".join(f'<Override PartName="{p}" ContentType="{t}"/>' for p, t in tipi) + "</Types>")
        z.writestr("_rels/.rels", rels([("rId1", REL + "/officeDocument", "ppt/presentation.xml"),
                                        ("rId2", "http://schemas.openxmlformats.org/package/2006/relationships/metadata/core-properties", "docProps/core.xml")]))
        z.writestr("docProps/core.xml", f'{TESTA}<cp:coreProperties xmlns:cp="http://schemas.openxmlformats.org/package/2006/metadata/core-properties" '
                   f'xmlns:dc="http://purl.org/dc/elements/1.1/"><dc:title>{_x(titolo)}</dc:title><dc:creator>{_x(autore)}</dc:creator></cp:coreProperties>')
        z.writestr("ppt/presentation.xml", f'{TESTA}<p:presentation {NS}><p:sldMasterIdLst><p:sldMasterId id="2147483648" r:id="rId1"/></p:sldMasterIdLst><p:sldIdLst>'
                   + "".join(f'<p:sldId id="{255 + i}" r:id="rId{i + 1}"/>' for i in range(1, n + 1))
                   + f'</p:sldIdLst><p:sldSz cx="{_e(W)}" cy="{_e(H)}"/><p:notesSz cx="6858000" cy="9144000"/></p:presentation>')
        z.writestr("ppt/_rels/presentation.xml.rels", rels([("rId1", REL + "/slideMaster", "slideMasters/slideMaster1.xml")] + [
            (f"rId{i + 1}", REL + "/slide", f"slides/slide{i}.xml") for i in range(1, n + 1)] + [(f"rId{n + 2}", REL + "/theme", "theme/theme1.xml")]))
        z.writestr("ppt/theme/theme1.xml", tema)
        z.writestr("ppt/slideMasters/slideMaster1.xml", master)
        z.writestr("ppt/slideMasters/_rels/slideMaster1.xml.rels", rels([("rId1", REL + "/slideLayout", "../slideLayouts/slideLayout1.xml"),
                   ("rId2", REL + "/slideLayout", "../slideLayouts/slideLayout2.xml"), ("rId3", REL + "/theme", "../theme/theme1.xml")]))
        for i, l in ((1, lay1), (2, lay2)):
            z.writestr(f"ppt/slideLayouts/slideLayout{i}.xml", l)
            z.writestr(f"ppt/slideLayouts/_rels/slideLayout{i}.xml.rels", rels([("rId1", REL + "/slideMaster", "../slideMasters/slideMaster1.xml")]))
        k = 0
        for i, s in enumerate(slides, 1):
            voci = [("rId1", REL + "/slideLayout", f"../slideLayouts/slideLayout{s.layout}.xml")]
            for j, m in enumerate(s.media, 1):
                k += 1
                z.writestr(f"ppt/media/foto{k}.jpeg", m, zipfile.ZIP_STORED)
                voci.append((f"rIdM{j}", REL + "/image", f"../media/foto{k}.jpeg"))
            z.writestr(f"ppt/slides/slide{i}.xml", s.xml())
            z.writestr(f"ppt/slides/_rels/slide{i}.xml.rels", rels(voci))
    return buf.getvalue()
