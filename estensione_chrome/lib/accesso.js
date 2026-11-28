/* "Sei entrato nel portale?" sì/no, per la pagina Canali del gestionale. Si guardano SOLO i testi dei pulsanti e dei
   link visibili (es. "Accedi" = fuori, "Esci" / "I miei annunci" = dentro). Nessun campo, nessun dato dell'account,
   nessun cookie: al service worker arriva un sì o un no. */
"use strict";
(function () {
  if (window.SkovoAccesso) return;
  const norm = s => String(s || "").normalize("NFD").replace(/[̀-ͯ]/g, "").toLowerCase().replace(/\s+/g, " ").trim();
  function stato(portale) {
    const conf = SKOVO.portali[portale];
    if (!conf || !conf.accesso) return null;
    const testi = [...document.querySelectorAll("a, button, [role=button], [role=menuitem]")].slice(0, 1500)
      .filter(el => { const r = el.getBoundingClientRect(); return r.width > 0 && r.height > 0; })
      .map(el => norm(el.getAttribute("aria-label") || el.innerText || el.textContent)).filter(t => t && t.length < 40);
    if (conf.accesso.dentro.some(d => testi.some(t => t === d || t.startsWith(d)))) return true;
    if (conf.accesso.fuori.some(f => testi.some(t => t === f || t.startsWith(f)))) return false;
    return null;
  }
  function controlla(portale) {
    setTimeout(() => {
      const s = stato(portale);
      if (s !== null) { try { chrome.runtime.sendMessage({tipo: "accesso", portale, loggato: s}, () => void chrome.runtime.lastError); } catch (e) {} }
    }, 2500);
  }
  /* Il commerciante toglie lui un suo annuncio sul portale (cliente, 28/11 20:34): se questa pagina è un annuncio
     pubblicato dal gestionale (lo sa il service worker) e poi compare la conferma di eliminazione, si avvisa il
     gestionale. Qui si guarda solo l'indirizzo della pagina e le frasi di conferma (SKOVO.portali[p].togli.chiuso). */
  function sentinella(portale) {
    const T = SKOVO.portali[portale] && SKOVO.portali[portale].togli;
    if (!T) return;
    const manda = msg => new Promise(ok => { try { chrome.runtime.sendMessage(msg, r => ok(chrome.runtime.lastError ? null : r)); } catch (e) { ok(null); } });
    let ultimo = "", fatto = false, t = null;
    const fine = Date.now() + 10 * 60e3;
    const guarda = async () => {
      if (fatto || Date.now() > fine) return;
      if (location.href !== ultimo) { ultimo = location.href; await manda({tipo: "visto_annuncio", url: location.href}); }
      const testo = (document.body && document.body.innerText || "").slice(0, 30000);
      if (T.chiuso.some(re => re.test(testo))) {
        const r = await manda({tipo: "eliminato_qui", url: location.href});
        if (r && r.noto) fatto = true;
      }
    };
    new MutationObserver(() => { clearTimeout(t); t = setTimeout(guarda, 800); })
      .observe(document.documentElement, {childList: true, subtree: true, characterData: true});
    guarda();
  }
  window.SkovoAccesso = {controlla, stato, sentinella};
  const p = SKOVO.portaleDi(location.href);
  if (p) { controlla(p); sentinella(p); }
})();
