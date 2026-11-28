/* Modalità "Impara": il commerciante clicca sul campo giusto e l'estensione ricorda il selettore (chrome.storage.local,
   per portale e per campo) per le volte successive. Durante la scelta i clic sulla pagina non arrivano al portale. */
"use strict";
(function () {
  if (window.SkovoImpara) return;
  const M = window.SkovoMotore;

  /* selettore stabile: id leggibile, name, aria-label, placeholder, altrimenti il percorso con nth-of-type */
  function selettore(el) {
    const unico = s => { try { return document.querySelectorAll(s).length === 1 && document.querySelector(s) === el; } catch (e) { return false; } };
    const tag = el.tagName.toLowerCase();
    if (el.id && !/\d{3,}|^[a-f0-9-]{16,}$|:r\w*:/i.test(el.id) && unico("#" + CSS.escape(el.id))) return "#" + CSS.escape(el.id);
    for (const a of ["name", "aria-label", "placeholder", "data-testid", "data-test", "data-qa"]) {
      const v = el.getAttribute(a);
      if (v && v.length < 80) { const s = `${tag}[${a}="${CSS.escape(v)}"]`; if (unico(s)) return s; }
    }
    const parti = [];
    for (let n = el; n && n.nodeType === 1 && n !== document.documentElement; n = n.parentElement) {
      let p = n.tagName.toLowerCase();
      if (n.id && !/\d{3,}/.test(n.id)) { parti.unshift("#" + CSS.escape(n.id)); break; }
      const fratelli = n.parentElement ? [...n.parentElement.children].filter(x => x.tagName === n.tagName) : [];
      if (fratelli.length > 1) p += `:nth-of-type(${fratelli.indexOf(n) + 1})`;
      parti.unshift(p);
      if (unico(parti.join(" > "))) break;
    }
    return parti.join(" > ");
  }

  /* dal punto cliccato al campo vero (una label porta al suo controllo, un contenitore al controllo dentro) */
  function campoDa(el) {
    if (!el) return null;
    if (el.matches(M.CONTROLLI)) return el;
    const l = el.closest("label");
    if (l && l.control) return l.control;
    for (let box = el, i = 0; box && i < 4; i++, box = box.parentElement) {
      const c = [...box.querySelectorAll(M.CONTROLLI)].filter(M.visibile);
      if (c.length === 1) return c[0];
    }
    return null;
  }

  let attivo = null;
  function scegli(nome) {
    return new Promise(ok => {
      fine();
      const velo = document.createElement("skovo-impara");
      const r = velo.attachShadow({mode: "open"});
      r.innerHTML = `<style>.v{position:fixed;left:50%;top:16px;transform:translateX(-50%);z-index:2147483647;background:#0b6b4f;color:#fff;
        font:600 14px/1.4 -apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,sans-serif;padding:10px 16px;border-radius:12px;box-shadow:0 8px 30px rgba(0,0,0,.3)}</style>
        <div class="v" data-skovo="impara">Clicca sul campo «${String(nome).replace(/[<>&]/g, "")}» nella pagina · Esc per annullare</div>`;
      document.documentElement.appendChild(velo);
      let segnato = null;
      const sopra = e => {
        const c = campoDa(e.target);
        if (segnato && segnato !== c) segnato.style.outline = segnato.dataset.skovoOutline || "";
        if (c && c !== segnato) { c.dataset.skovoOutline = c.style.outline; c.style.outline = "3px solid #0b6b4f"; }
        segnato = c;
      };
      const premi = e => {
        if (!e.isTrusted || e.composedPath().some(n => n.tagName === "SKOVO-PANNELLO")) return;
        e.preventDefault(); e.stopImmediatePropagation();
        const c = campoDa(e.target);
        if (!c) return;
        fine();
        ok({el: c, selettore: selettore(c)});
      };
      const tasto = e => { if (e.key === "Escape") { fine(); ok(null); } };
      ["pointerdown", "mousedown", "click"].forEach(t => document.addEventListener(t, premi, true));
      document.addEventListener("mouseover", sopra, true);
      document.addEventListener("keydown", tasto, true);
      attivo = () => {
        ["pointerdown", "mousedown", "click"].forEach(t => document.removeEventListener(t, premi, true));
        document.removeEventListener("mouseover", sopra, true);
        document.removeEventListener("keydown", tasto, true);
        if (segnato) segnato.style.outline = segnato.dataset.skovoOutline || "";
        velo.remove();
      };
    });
  }
  function fine() { if (attivo) { const a = attivo; attivo = null; a(); } }

  window.SkovoImpara = {scegli, selettore, fine};
})();
