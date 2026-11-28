/* Valori comuni per gli adattatori: ogni funzione dà un elenco di testi possibili (il motore sceglie l'opzione del
   portale che corrisponde meglio, nell'ordine). Così un adattatore nuovo si scrive in poche righe. */
"use strict";
(function () {
  if (window.SkovoValori) return;
  const MESI = {it: ["Gennaio", "Febbraio", "Marzo", "Aprile", "Maggio", "Giugno", "Luglio", "Agosto", "Settembre", "Ottobre", "Novembre", "Dicembre"],
                de: ["Januar", "Februar", "März", "April", "Mai", "Juni", "Juli", "August", "September", "Oktober", "November", "Dezember"],
                en: ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"]};
  const CARB = {
    it: {benzina: ["Benzina"], diesel: ["Diesel", "Gasolio"], gpl: ["GPL", "Benzina/GPL", "Gpl"], metano: ["Metano", "Benzina/Metano"],
         ibrida: ["Ibrida", "Elettrica/Benzina", "Ibrido", "Hybrid"], elettrica: ["Elettrica", "Elettrico"]},
    de: {benzina: ["Benzin"], diesel: ["Diesel"], gpl: ["Autogas (LPG)", "LPG", "Autogas"], metano: ["Erdgas (CNG)", "CNG", "Erdgas"],
         ibrida: ["Hybrid (Benzin/Elektro)", "Hybrid"], elettrica: ["Elektro"]},
    en: {benzina: ["Petrol", "Gasoline"], diesel: ["Diesel"], gpl: ["LPG"], metano: ["CNG", "Natural gas"], ibrida: ["Hybrid"], elettrica: ["Electric"]}
  };
  const CAMBIO = {it: {manuale: ["Manuale"], automatico: ["Automatico", "Automatica", "Semiautomatico"]},
                  de: {manuale: ["Schaltgetriebe", "Manuell"], automatico: ["Automatik"]},
                  en: {manuale: ["Manual"], automatico: ["Automatic"]}};
  const CARR = {
    it: {citycar: ["City car", "Citycar", "Utilitaria", "Berlina"], berlina: ["Berlina"], "station wagon": ["Station wagon", "Station Wagon", "SW"],
         suv: ["SUV/Fuoristrada", "SUV", "Fuoristrada", "SUV/Fuoristrada/Pick-up"], monovolume: ["Monovolume", "Van/Monovolume"],
         coupe: ["Coupé", "Coupe"], cabrio: ["Cabrio", "Cabriolet", "Spider"], "pick-up": ["Pick-up", "Pickup"], furgone: ["Furgone", "Veicolo commerciale"]},
    de: {citycar: ["Kleinwagen"], berlina: ["Limousine"], "station wagon": ["Kombi"], suv: ["SUV/Geländewagen/Pickup", "SUV", "Geländewagen"],
         monovolume: ["Van/Kleinbus", "Van"], coupe: ["Sportwagen/Coupé", "Coupé"], cabrio: ["Cabrio/Roadster", "Cabrio"], "pick-up": ["Pickup"], furgone: ["Transporter"]},
    en: {citycar: ["Small car"], berlina: ["Saloon", "Sedan"], "station wagon": ["Estate", "Wagon"], suv: ["SUV"], monovolume: ["Van", "MPV"],
         coupe: ["Coupe"], cabrio: ["Convertible"], "pick-up": ["Pickup"], furgone: ["Van"]}
  };
  const pad = n => String(n).padStart(2, "0");
  window.SkovoValori = {
    mese: (s, lg = "it") => s.mese ? [MESI[lg][s.mese - 1], pad(s.mese), String(s.mese)] : null,
    meseAnno: s => s.mese && s.anno ? [`${pad(s.mese)}/${s.anno}`] : null,
    carburante: (s, lg = "it") => s.carburante ? (CARB[lg][s.carburante] || [s.carburante_testo]) : null,
    cambio: (s, lg = "it") => s.cambio ? (CAMBIO[lg][s.cambio] || [s.cambio_testo]) : null,
    carrozzeria: (s, lg = "it") => s.carrozzeria ? (CARR[lg][s.carrozzeria] || [s.carrozzeria_testo]) : null,
    numero: v => v == null ? null : String(Math.round(v)),
    comune: s => s.comune ? [s.comune, s.cap ? `${s.comune} (${s.provincia || ""})` : null].filter(Boolean) : null,
    /* testo per i portali italiani: descrizione + dotazioni, se la descrizione non le ha già */
    descrizione: s => {
      const d = s.descrizione || "";
      const dot = (s.dotazioni || []).filter(x => !d.includes(x));
      return [d, dot.length ? "Dotazioni: " + dot.join(", ") + "." : ""].filter(Boolean).join("\n\n") || null;
    },
    testoEstero: (s, lg, cosa) => (s.lingue && s.lingue[lg] && s.lingue[lg][cosa]) || (s.lingue && s.lingue.en && s.lingue.en[cosa]) || null
  };
})();
