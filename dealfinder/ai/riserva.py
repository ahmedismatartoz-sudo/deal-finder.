"""Il modello di riserva: quando il credito di Anthropic è finito, Jarvis e l'assistente dei clienti rispondono con OpenAI.

Prende gli stessi argomenti di messages.create e ridà una risposta con la stessa forma (content, stop_reason, usage), così
chi chiama non cambia niente. Usa la Responses API (GPT-6.2 Sol chiama strumenti solo da lì). Si spegne con AI_RISERVA=off.
Il deal finder NON passa di qui: farebbe migliaia di chiamate."""
from __future__ import annotations

import hashlib
import json
import logging
import os
import re
import time
from types import SimpleNamespace as O

log = logging.getLogger(__name__)
URL = "https://api.openai.com/v1/responses"
STRUMENTI_MAX = 128                                        # solo se il servizio rifiuta l'elenco intero
_STATO = {"pochi": False, "fermo_fino": 0.0}


def modello() -> str:
    return os.environ.get("AI_RISERVA_MODEL") or "gpt-6.2-sol"


def attiva() -> bool:
    return bool(os.environ.get("OPENAI_API_KEY")) and os.environ.get("AI_RISERVA", "on").lower() not in ("off", "0", "no") \
        and time.time() >= _STATO["fermo_fino"]


def _c(b, k, d=None):
    return b.get(k, d) if isinstance(b, dict) else getattr(b, k, d)


def _parte(b) -> dict | None:
    t = _c(b, "type")
    if t == "text":
        return {"type": "input_text", "text": _c(b, "text") or ""}
    s = _c(b, "source") or {}
    if t == "image":
        u = _c(s, "url") if _c(s, "type") == "url" else f"data:{_c(s, 'media_type')};base64,{_c(s, 'data')}"
        return {"type": "input_image", "image_url": u}
    if t == "document":
        if _c(s, "type") == "text":
            return {"type": "input_text", "text": _c(s, "data") or ""}
        if _c(s, "type") == "base64":
            return {"type": "input_file", "filename": _c(b, "title") or "documento.pdf",
                    "file_data": f"data:{_c(s, 'media_type')};base64,{_c(s, 'data')}"}
    return None


def _entrata(messaggi: list) -> list:
    out: list = []
    for m in messaggi:
        cont, chi = m["content"], m["role"]
        if isinstance(cont, str):
            out.append({"role": chi, "content": cont})
            continue
        parti: list = []

        def scarica():
            if parti:
                out.append({"role": chi, "content": "".join(p["text"] for p in parti) if chi == "assistant" else list(parti)})
                parti.clear()
        for b in cont:
            t = _c(b, "type")
            if t == "tool_use":
                scarica()
                out.append({"type": "function_call", "call_id": _c(b, "id"), "name": _c(b, "name"),
                            "arguments": json.dumps(_c(b, "input") or {}, ensure_ascii=False, default=str)})
            elif t == "tool_result":
                scarica()
                r = _c(b, "content")
                if isinstance(r, list):
                    pp = [p for p in (_parte(x) for x in r) if p]
                    r = pp if any(p["type"] != "input_text" for p in pp) else "\n".join(p["text"] for p in pp)
                out.append({"type": "function_call_output", "call_id": _c(b, "tool_use_id"), "output": r or ""})
            else:
                p = _parte(b)
                if p and (chi != "assistant" or p["type"] == "input_text"):
                    parti.append(p)
        scarica()
    return out


def _parole(messaggi: list) -> set:
    testo = " ".join(json.dumps(m["content"], ensure_ascii=False, default=str)[-3000:] for m in messaggi[-3:])
    return {p[:5] for p in re.findall(r"[a-zà-ù]{4,}", testo.lower())}


def _strumenti(tools: list, messaggi: list) -> list:
    t = [x for x in tools if x.get("input_schema")]
    if _STATO["pochi"] and len(t) > STRUMENTI_MAX:         # restano quelli che somigliano di più alla frase, nell'ordine di sempre
        pp = _parole(messaggi)
        usati = {_c(b, "name") for m in messaggi if isinstance(m["content"], list) for b in m["content"] if _c(b, "type") == "tool_use"}
        voti = [(x["name"] in usati, len(pp & {p[:5] for p in re.findall(r"[a-zà-ù]{4,}", (x["name"] + " " + x.get("description", "")).lower())}), -i)
                for i, x in enumerate(t)]
        tieni = set(sorted(range(len(t)), key=lambda i: voti[i], reverse=True)[:STRUMENTI_MAX])
        t = [x for i, x in enumerate(t) if i in tieni]
    # strict va detto: qui di fabbrica è acceso e renderebbe obbligatori tutti i campi facoltativi
    return [{"type": "function", "name": x["name"], "description": (x.get("description") or "")[:1024], "parameters": x["input_schema"], "strict": False}
            for x in t]


def richiesta(kw: dict) -> dict:
    s = kw.get("system") or ""
    s = s if isinstance(s, str) else "\n".join(_c(b, "text") or "" for b in s)
    r = {"model": modello(), "instructions": s, "input": _entrata(kw["messages"]), "store": False,
         "reasoning": {"effort": os.environ.get("AI_RISERVA_SFORZO") or "low"},
         "max_output_tokens": int(kw.get("max_tokens") or 1200) + 4000,          # il ragionamento conta nell'uscita
         "prompt_cache_key": hashlib.sha256(s[:4000].encode()).hexdigest()[:32]}
    t = _strumenti(kw.get("tools") or [], kw["messages"])
    if t:
        r["tools"] = t
        sc = kw.get("tool_choice") or {}
        r["tool_choice"] = {"any": "required", "none": "none"}.get(sc.get("type"), "auto") if sc.get("type") != "tool" \
            else {"type": "function", "name": sc["name"]}
    return r


class _Blocco(O):
    def model_dump(self, **_k) -> dict:
        return dict(vars(self))


def leggi(d: dict) -> O:
    """La risposta di OpenAI con la forma di quella di Anthropic. Uno strumento con argomenti a metà non parte mai."""
    blocchi, rotto = [], False
    for x in d.get("output") or []:
        if x.get("type") == "message":
            t = "".join(p.get("text") or p.get("refusal") or "" for p in x.get("content") or [])
            if t:
                blocchi.append(_Blocco(type="text", text=t))
        elif x.get("type") == "function_call":
            try:
                a = json.loads(x.get("arguments") or "{}")
            except ValueError:
                rotto = True
                continue
            blocchi.append(_Blocco(type="tool_use", id=x["call_id"], name=x["name"], input=a if isinstance(a, dict) else {}))
    u = d.get("usage") or {}
    letti = int((u.get("input_tokens_details") or {}).get("cached_tokens") or 0)
    fine = "max_tokens" if rotto or d.get("status") == "incomplete" else "tool_use" if any(b.type == "tool_use" for b in blocchi) else "end_turn"
    return O(content=blocchi, stop_reason=fine, model=d.get("model") or modello(), riserva=modello(),
             usage=O(input_tokens=max(0, int(u.get("input_tokens") or 0) - letti), output_tokens=int(u.get("output_tokens") or 0),
                     cache_read_input_tokens=letti, cache_creation_input_tokens=0))


def _manda(corpo: dict, attesa: float = 120):
    import httpx
    return httpx.post(URL, json=corpo, headers={"Authorization": "Bearer " + os.environ["OPENAI_API_KEY"]}, timeout=httpx.Timeout(attesa, connect=8))


def crea(**kw) -> O:
    for prova in range(3):
        r = _manda(richiesta(kw), float(kw.get("timeout") or 120))
        if r.status_code < 300:
            return leggi(r.json())
        t = r.text[:600]
        if re.search(r"insufficient_quota|billing|exceeded your current quota", t):
            _STATO["fermo_fino"] = time.time() + 600
            log.warning("AI_RISERVA: anche il credito di OpenAI è finito")
            break
        if r.status_code == 400 and not _STATO["pochi"] and "tools" in t and re.search(r"maximum|too (many|long)|at most|128", t):
            _STATO["pochi"] = True
            continue
        if r.status_code not in (408, 409, 429) and r.status_code < 500:
            break
        time.sleep(1 + prova)
    log.warning("AI_RISERVA %s: %s %s", modello(), r.status_code, t[:300])
    raise RuntimeError(f"riserva {r.status_code}")
