/* Adattatore Autosupermarket.it: struttura pronta con le etichette italiane più comuni dei moduli di inserimento auto.
   Da tarare su una sessione vera (README, "Tarare un adattatore"): finché non è tarato, quello che non trova finisce
   tra i campi ✗ e il commerciante può usare "Impara". */
"use strict";
(function () {
  const V = window.SkovoValori;
  window.SkovoAdattatori = window.SkovoAdattatori || {};
  window.SkovoAdattatori.autosupermarket = {
    attesa: 4000,
    campi: [
      {chiave: "marca", nome: "Marca", etichette: ["Marca"], selettori: ['[name="marca"]', '[name="brand"]', '[name="make"]'], tipo: "scelta", valore: s => s.marca},
      {chiave: "modello", nome: "Modello", etichette: ["Modello"], selettori: ['[name="modello"]', '[name="model"]'], tipo: "scelta", aspetta: true, valore: s => s.modello},
      {chiave: "versione", nome: "Versione", etichette: ["Versione", "Allestimento"], selettori: ['[name="versione"]', '[name="version"]'], facoltativo: true, libero: true, valore: s => s.versione},
      {chiave: "anno", nome: "Anno", etichette: ["Anno di immatricolazione", "Immatricolazione", "Anno"], selettori: ['[name="anno"]', '[name="year"]'], tipo: "scelta", valore: s => V.numero(s.anno)},
      {chiave: "mese", nome: "Mese", etichette: ["Mese di immatricolazione", "Mese"], selettori: ['[name="mese"]', '[name="month"]'], tipo: "scelta", facoltativo: true, valore: s => V.mese(s)},
      {chiave: "km", nome: "Chilometraggio", etichette: ["Chilometraggio", "Km", "Chilometri percorsi"], selettori: ['[name="km"]', '[name="mileage"]'], valore: s => V.numero(s.km)},
      {chiave: "carburante", nome: "Alimentazione", etichette: ["Alimentazione", "Carburante"], selettori: ['[name="alimentazione"]', '[name="fuel"]'], tipo: "scelta", valore: s => V.carburante(s)},
      {chiave: "cambio", nome: "Cambio", etichette: ["Cambio"], selettori: ['[name="cambio"]', '[name="gearbox"]'], tipo: "scelta", valore: s => V.cambio(s)},
      {chiave: "potenza", nome: "Potenza (kW)", etichette: ["Potenza (kW)", "Potenza kW", "Potenza"], selettori: ['[name="kw"]', '[name="power"]'], facoltativo: true, valore: s => V.numero(s.potenza_kw)},
      {chiave: "carrozzeria", nome: "Carrozzeria", etichette: ["Carrozzeria", "Tipologia"], selettori: ['[name="carrozzeria"]'], tipo: "scelta", facoltativo: true, valore: s => V.carrozzeria(s)},
      {chiave: "colore", nome: "Colore", etichette: ["Colore"], selettori: ['[name="colore"]', '[name="color"]'], tipo: "scelta", facoltativo: true, libero: true, valore: s => s.colore},
      {chiave: "porte", nome: "Porte", etichette: ["Porte", "Numero porte"], selettori: ['[name="porte"]'], tipo: "scelta", facoltativo: true, valore: s => V.numero(s.porte)},
      {chiave: "prezzo", nome: "Prezzo", etichette: ["Prezzo", "Prezzo (€)"], selettori: ['[name="prezzo"]', '[name="price"]'], valore: s => V.numero(s.prezzo)},
      {chiave: "titolo", nome: "Titolo", etichette: ["Titolo", "Titolo annuncio"], selettori: ['[name="titolo"]', '[name="title"]'], facoltativo: true, valore: s => s.titolo},
      {chiave: "descrizione", nome: "Descrizione", etichette: ["Descrizione", "Note", "Testo annuncio"], selettori: ['[name="descrizione"]', "textarea"], valore: s => V.descrizione(s)},
      {chiave: "comune", nome: "Comune", etichette: ["Comune", "Località", "Città"], selettori: ['[name="comune"]', '[name="city"]'], tipo: "scelta", facoltativo: true, libero: true, valore: s => V.comune(s)},
      {chiave: "cap", nome: "CAP", etichette: ["CAP"], selettori: ['[name="cap"]', '[name="zip"]'], facoltativo: true, valore: s => s.cap},
      {chiave: "foto", nome: "Foto", etichette: ["Foto", "Immagini", "Carica foto"], selettori: ['input[type=file][accept*="image"]'], tipo: "foto"}
    ]
  };
})();
