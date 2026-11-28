/* Adattatore Subito (modulo "Inserisci annuncio", categoria Auto).
   Etichette prese dal modulo pubblico come lo conosciamo; i selettori di riserva sono IPOTESI da tarare su una
   sessione vera (vedi README, "Tarare un adattatore"). Ogni campo: chiave, nome (per il pannello), etichette visibili
   in ordine di preferenza, selettori di riserva, tipo (testo | scelta | foto), valore(scheda), facoltativo, aspetta
   (il campo arriva dopo un altro, es. Modello dopo Marca). */
"use strict";
(function () {
  const V = window.SkovoValori;
  window.SkovoAdattatori = window.SkovoAdattatori || {};
  window.SkovoAdattatori.subito = {
    attesa: 4000,
    /* il modulo di Subito chiede prima la categoria: se c'è la scelta, Auto */
    async prima(M) {
      const cat = M.trova({etichette: ["Categoria"], selettori: ['[name="category"]', "#category"]});
      if (cat) await M.compilaCampo({tipo: "scelta"}, cat, ["Auto"], 3000);
    },
    campi: [
      {chiave: "titolo", nome: "Titolo", etichette: ["Titolo", "Titolo dell'annuncio", "Oggetto"], selettori: ['[name="subject"]', "#subject"], valore: s => s.titolo},
      {chiave: "marca", nome: "Marca", etichette: ["Marca"], selettori: ['[name="brand"]', '[name="carbrand"]', "#brand"], tipo: "scelta", valore: s => s.marca},
      {chiave: "modello", nome: "Modello", etichette: ["Modello"], selettori: ['[name="model"]', '[name="carmodel"]', "#model"], tipo: "scelta", aspetta: true, valore: s => s.modello},
      {chiave: "versione", nome: "Versione", etichette: ["Versione", "Allestimento"], selettori: ['[name="version"]', '[name="carversion"]'], tipo: "scelta", aspetta: true, facoltativo: true, libero: true, valore: s => s.versione},
      {chiave: "anno", nome: "Anno immatricolazione", etichette: ["Anno di immatricolazione", "Immatricolazione", "Anno"], selettori: ['[name="year"]', '[name="regdate"]'], tipo: "scelta", valore: s => V.numero(s.anno)},
      {chiave: "mese", nome: "Mese immatricolazione", etichette: ["Mese di immatricolazione", "Mese"], selettori: ['[name="month"]'], tipo: "scelta", facoltativo: true, valore: s => V.mese(s)},
      {chiave: "km", nome: "Chilometraggio", etichette: ["Chilometraggio", "Km", "Chilometri"], selettori: ['[name="mileage"]', '[name="km"]'], valore: s => V.numero(s.km)},
      {chiave: "carburante", nome: "Carburante", etichette: ["Carburante", "Alimentazione"], selettori: ['[name="fuel"]'], tipo: "scelta", valore: s => V.carburante(s)},
      {chiave: "cambio", nome: "Cambio", etichette: ["Cambio", "Tipo di cambio"], selettori: ['[name="gearbox"]', '[name="gear"]'], tipo: "scelta", valore: s => V.cambio(s)},
      {chiave: "carrozzeria", nome: "Tipo di veicolo", etichette: ["Tipo di veicolo", "Carrozzeria", "Tipologia"], selettori: ['[name="car_type"]'], tipo: "scelta", facoltativo: true, valore: s => V.carrozzeria(s)},
      {chiave: "potenza", nome: "Potenza (kW)", etichette: ["Potenza kW", "Potenza (kW)", "Potenza"], selettori: ['[name="power"]', '[name="kw"]'], facoltativo: true, valore: s => V.numero(s.potenza_kw)},
      {chiave: "colore", nome: "Colore", etichette: ["Colore", "Colore esterno"], selettori: ['[name="color"]'], tipo: "scelta", facoltativo: true, libero: true, valore: s => s.colore},
      {chiave: "porte", nome: "Porte", etichette: ["Numero di porte", "Porte"], selettori: ['[name="doors"]'], tipo: "scelta", facoltativo: true, valore: s => V.numero(s.porte)},
      {chiave: "posti", nome: "Posti", etichette: ["Numero di posti", "Posti"], selettori: ['[name="seats"]'], tipo: "scelta", facoltativo: true, valore: s => V.numero(s.posti)},
      {chiave: "descrizione", nome: "Descrizione", etichette: ["Descrizione", "Testo dell'annuncio"], selettori: ['[name="body"]', "textarea"], valore: s => V.descrizione(s)},
      {chiave: "prezzo", nome: "Prezzo", etichette: ["Prezzo", "Prezzo (€)", "Prezzo in euro"], selettori: ['[name="price"]'], valore: s => V.numero(s.prezzo)},
      {chiave: "comune", nome: "Comune", etichette: ["Comune", "Località", "Dove si trova", "Città"], selettori: ['[name="town"]', '[name="city"]'], tipo: "scelta", valore: s => V.comune(s)},
      {chiave: "foto", nome: "Foto", etichette: ["Foto", "Immagini", "Aggiungi foto"], selettori: ['input[type=file][accept*="image"]'], tipo: "foto"}
    ]
  };
})();
