/* Adattatore mobile.de (vendita all'estero): modulo in tedesco (o in inglese), testi in tedesco scritti dal
   gestionale con l'AI veloce (inglese di riserva). Etichette dal sito pubblico; da tarare su una sessione vera. */
"use strict";
(function () {
  const V = window.SkovoValori;
  const lg = () => (document.documentElement.lang || "de").toLowerCase().startsWith("en") ? "en" : "de";
  window.SkovoAdattatori = window.SkovoAdattatori || {};
  window.SkovoAdattatori.mobilede = {
    attesa: 4000,
    campi: [
      {chiave: "marca", nome: "Marke", etichette: ["Marke", "Make"], selettori: ['[name="makeId"]', '[name="make"]'], tipo: "scelta", valore: s => s.marca},
      {chiave: "modello", nome: "Modell", etichette: ["Modell", "Model"], selettori: ['[name="modelId"]', '[name="model"]'], tipo: "scelta", aspetta: true, valore: s => s.modello},
      {chiave: "versione", nome: "Modellvariante", etichette: ["Modellvariante", "Modellbezeichnung", "Variant"], selettori: ['[name="modelDescription"]'], facoltativo: true, valore: s => s.versione},
      {chiave: "mese", nome: "Erstzulassung Monat", etichette: ["Monat", "Erstzulassung Monat", "Month"], selettori: ['[name="firstRegistrationMonth"]'], tipo: "scelta", valore: s => V.mese(s, lg())},
      {chiave: "anno", nome: "Erstzulassung Jahr", etichette: ["Jahr", "Erstzulassung Jahr", "Erstzulassung", "Year"], selettori: ['[name="firstRegistrationYear"]'], tipo: "scelta", valore: s => V.numero(s.anno)},
      {chiave: "km", nome: "Kilometerstand", etichette: ["Kilometerstand", "Kilometerstand (km)", "Mileage"], selettori: ['[name="mileage"]'], valore: s => V.numero(s.km)},
      {chiave: "carburante", nome: "Kraftstoffart", etichette: ["Kraftstoffart", "Kraftstoff", "Fuel type"], selettori: ['[name="fuel"]'], tipo: "scelta", valore: s => V.carburante(s, lg())},
      {chiave: "cambio", nome: "Getriebe", etichette: ["Getriebe", "Transmission"], selettori: ['[name="transmission"]'], tipo: "scelta", valore: s => V.cambio(s, lg())},
      {chiave: "potenza", nome: "Leistung (kW)", etichette: ["Leistung (kW)", "Leistung", "Power (kW)"], selettori: ['[name="power"]'], valore: s => V.numero(s.potenza_kw)},
      {chiave: "carrozzeria", nome: "Fahrzeugtyp", etichette: ["Fahrzeugtyp", "Karosserieform", "Category"], selettori: ['[name="category"]'], tipo: "scelta", facoltativo: true, valore: s => V.carrozzeria(s, lg())},
      {chiave: "colore", nome: "Außenfarbe", etichette: ["Außenfarbe", "Farbe", "Colour"], selettori: ['[name="exteriorColor"]'], tipo: "scelta", facoltativo: true, libero: true, valore: s => s.colore},
      {chiave: "porte", nome: "Anzahl Türen", etichette: ["Anzahl der Türen", "Türen", "Doors"], selettori: ['[name="doors"]'], tipo: "scelta", facoltativo: true, valore: s => V.numero(s.porte)},
      {chiave: "posti", nome: "Sitzplätze", etichette: ["Anzahl Sitzplätze", "Sitzplätze", "Seats"], selettori: ['[name="seats"]'], tipo: "scelta", facoltativo: true, valore: s => V.numero(s.posti)},
      {chiave: "prezzo", nome: "Preis", etichette: ["Preis (€)", "Preis", "Price"], selettori: ['[name="price"]'], valore: s => V.numero(s.prezzo)},
      {chiave: "titolo", nome: "Titel", etichette: ["Titel", "Überschrift", "Title"], selettori: ['[name="title"]'], facoltativo: true, valore: s => V.testoEstero(s, lg(), "titolo")},
      {chiave: "descrizione", nome: "Beschreibung", etichette: ["Fahrzeugbeschreibung", "Beschreibung", "Description"], selettori: ['[name="description"]', "textarea"], valore: s => V.testoEstero(s, lg(), "descrizione")},
      {chiave: "cap", nome: "PLZ", etichette: ["PLZ", "Postleitzahl", "Postcode"], selettori: ['[name="zipcode"]'], facoltativo: true, valore: s => s.cap},
      {chiave: "foto", nome: "Bilder", etichette: ["Bilder", "Fotos", "Photos"], selettori: ['input[type=file][accept*="image"]'], tipo: "foto"}
    ]
  };
})();
