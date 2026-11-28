/* Adattatore Facebook Marketplace: SOLO la pagina per creare un annuncio di veicolo nel tuo account
   (facebook.com/marketplace/create/vehicle). Nessuna lettura di dati di Facebook: si compila il modulo e basta.
   Le etichette sono quelle italiane di Marketplace; i campi sono caselle con elenco (combobox). Da tarare su una
   sessione vera (README). */
"use strict";
(function () {
  const V = window.SkovoValori;
  window.SkovoAdattatori = window.SkovoAdattatori || {};
  window.SkovoAdattatori.facebook = {
    attesa: 5000,
    async prima(M) {
      const tipo = M.trova({etichette: ["Tipo di veicolo"]});
      if (tipo) await M.compilaCampo({tipo: "scelta"}, tipo, ["Auto/furgone", "Auto/camion", "Auto"], 3000);
    },
    campi: [
      {chiave: "foto", nome: "Foto", etichette: ["Aggiungi foto", "Foto"], selettori: ['input[type=file][accept*="image"]'], tipo: "foto"},
      {chiave: "comune", nome: "Luogo", etichette: ["Luogo", "Posizione"], tipo: "scelta", aspetta: true, valore: s => V.comune(s)},
      {chiave: "anno", nome: "Anno", etichette: ["Anno"], tipo: "scelta", aspetta: true, valore: s => V.numero(s.anno)},
      {chiave: "marca", nome: "Marca", etichette: ["Marca"], tipo: "scelta", libero: true, valore: s => s.marca},
      {chiave: "modello", nome: "Modello", etichette: ["Modello"], libero: true, valore: s => s.modello},
      {chiave: "km", nome: "Chilometraggio", etichette: ["Chilometraggio", "Chilometri"], valore: s => V.numero(s.km)},
      {chiave: "prezzo", nome: "Prezzo", etichette: ["Prezzo"], valore: s => V.numero(s.prezzo)},
      {chiave: "carrozzeria", nome: "Carrozzeria", etichette: ["Tipo di carrozzeria", "Carrozzeria"], tipo: "scelta", facoltativo: true, valore: s => V.carrozzeria(s)},
      {chiave: "colore", nome: "Colore esterno", etichette: ["Colore esterno"], tipo: "scelta", facoltativo: true, valore: s => s.colore},
      {chiave: "carburante", nome: "Tipo di carburante", etichette: ["Tipo di carburante", "Carburante"], tipo: "scelta", valore: s => V.carburante(s)},
      {chiave: "cambio", nome: "Cambio", etichette: ["Cambio", "Trasmissione"], tipo: "scelta", facoltativo: true, valore: s => V.cambio(s)},
      {chiave: "descrizione", nome: "Descrizione", etichette: ["Descrizione"], valore: s => [s.titolo, V.descrizione(s)].filter(Boolean).join("\n\n")}
    ]
  };
})();
