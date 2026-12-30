/* 30/12: un documento aperto in una scheda nuova. L'accesso è nella memoria del browser: si chiede il link firmato e si apre il documento. */
(async () => {
  const h = document.querySelector("h1"), p = document.querySelector("p"), a = document.querySelector("a");
  const no = (titolo, testo, tasto, dove) => { h.textContent = titolo; p.textContent = testo; a.textContent = tasto; a.setAttribute("href", dove); a.hidden = false; };
  let t = null;
  try { t = JSON.parse(localStorage.getItem("scovo.token") || "null"); } catch (e) { /* memoria chiusa: si entra */ }
  if (!t) return no("Entra per continuare", "Per aprire il documento devi entrare nel tuo account.", "Entra", "/#/entra");
  try {
    const r = await fetch("/api/studio/documento/apri", {method: "POST", headers: {"Content-Type": "application/json", Authorization: "Bearer " + t},
      body: JSON.stringify({percorso: location.pathname + location.search})});
    if (r.status === 401) return no("Entra per continuare", "Il tuo accesso è scaduto: entra e tocca di nuovo il documento.", "Entra", "/#/entra");
    const d = await r.json();
    if (!r.ok || !/^\/documento\//.test(d.link || "")) throw new Error("no");
    location.replace(d.link);
  } catch (e) { no("Non si apre", "Controlla la connessione e riprova.", "Riprova", location.pathname + location.search); }
})();
