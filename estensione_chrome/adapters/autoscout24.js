/* Adattatore AutoScout24 (area venditore / "Vendi la tua auto"). Etichette in italiano dal sito pubblico; i
   selettori di riserva sono IPOTESI da tarare su una sessione vera (README, "Tarare un adattatore"). */
"use strict";
(function () {
  const V = window.SkovoValori;
  window.SkovoAdattatori = window.SkovoAdattatori || {};
  window.SkovoAdattatori.autoscout24 = {
    attesa: 4000,
    campi: [
      {chiave: "marca", nome: "Marca", etichette: ["Marca"], selettori: ['[name="make"]', '[data-testid="make"] input', "#make"], tipo: "scelta", valore: s => s.marca},
      {chiave: "modello", nome: "Modello", etichette: ["Modello"], selettori: ['[name="model"]', '[data-testid="model"] input'], tipo: "scelta", aspetta: true, valore: s => s.modello},
      {chiave: "versione", nome: "Versione", etichette: ["Versione", "Allestimento", "Versione del modello"], selettori: ['[name="version"]', '[name="modelVersion"]'], facoltativo: true, valore: s => s.versione},
      {chiave: "immatricolazione", nome: "Prima immatricolazione", etichette: ["Prima immatricolazione", "Immatricolazione (mm/aaaa)"], selettori: ['[name="firstRegistration"]'], facoltativo: true, valore: s => V.meseAnno(s)},
      {chiave: "mese", nome: "Mese", etichette: ["Mese", "Mese di immatricolazione"], selettori: ['[name="firstRegistrationMonth"]'], tipo: "scelta", facoltativo: true, valore: s => V.mese(s)},
      {chiave: "anno", nome: "Anno", etichette: ["Anno", "Anno di immatricolazione"], selettori: ['[name="firstRegistrationYear"]'], tipo: "scelta", valore: s => V.numero(s.anno)},
      {chiave: "km", nome: "Chilometraggio", etichette: ["Chilometraggio", "Chilometraggio (km)", "Km"], selettori: ['[name="mileage"]'], valore: s => V.numero(s.km)},
      {chiave: "carburante", nome: "Carburante", etichette: ["Carburante", "Alimentazione"], selettori: ['[name="fuelType"]', '[name="fuel"]'], tipo: "scelta", valore: s => V.carburante(s)},
      {chiave: "cambio", nome: "Cambio", etichette: ["Tipo di cambio", "Cambio"], selettori: ['[name="transmission"]', '[name="gearbox"]'], tipo: "scelta", valore: s => V.cambio(s)},
      {chiave: "potenza", nome: "Potenza (kW)", etichette: ["Potenza (kW)", "Potenza kW", "Potenza"], selettori: ['[name="power"]', '[name="powerKw"]'], valore: s => V.numero(s.potenza_kw)},
      {chiave: "carrozzeria", nome: "Carrozzeria", etichette: ["Carrozzeria", "Tipo di carrozzeria"], selettori: ['[name="bodyType"]'], tipo: "scelta", facoltativo: true, valore: s => V.carrozzeria(s)},
      {chiave: "colore", nome: "Colore", etichette: ["Colore esterno", "Colore"], selettori: ['[name="bodyColor"]', '[name="color"]'], tipo: "scelta", facoltativo: true, libero: true, valore: s => s.colore},
      {chiave: "porte", nome: "Porte", etichette: ["Porte", "Numero di porte"], selettori: ['[name="doors"]'], tipo: "scelta", facoltativo: true, valore: s => V.numero(s.porte)},
      {chiave: "posti", nome: "Posti", etichette: ["Posti", "Numero di posti"], selettori: ['[name="seats"]'], tipo: "scelta", facoltativo: true, valore: s => V.numero(s.posti)},
      {chiave: "prezzo", nome: "Prezzo", etichette: ["Prezzo (€)", "Prezzo", "Prezzo di vendita"], selettori: ['[name="price"]'], valore: s => V.numero(s.prezzo)},
      {chiave: "titolo", nome: "Titolo", etichette: ["Titolo annuncio", "Titolo dell'annuncio"], selettori: ['[name="title"]', '[name="listingTitle"]'], facoltativo: true, valore: s => s.titolo},
      {chiave: "descrizione", nome: "Descrizione", etichette: ["Descrizione del veicolo", "Descrizione", "Note"], selettori: ['[name="description"]', "textarea"], valore: s => V.descrizione(s)},
      {chiave: "cap", nome: "CAP", etichette: ["CAP", "Codice postale"], selettori: ['[name="zip"]', '[name="zipCode"]'], facoltativo: true, valore: s => s.cap},
      {chiave: "foto", nome: "Foto", etichette: ["Foto", "Immagini", "Carica foto"], selettori: ['input[type=file][accept*="image"]'], tipo: "foto"}
    ]
  };
})();
