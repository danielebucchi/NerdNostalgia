/**
 * Dati del titolare dell'attività, usati da footer, informativa privacy,
 * condizioni di vendita e recesso.
 *
 * I valori tra parentesi quadre sono SEGNAPOSTO da compilare prima di andare
 * online: non sono dati veri. `segnaposto()` dice quali mancano ancora.
 */
export const AZIENDA = {
  /** Ditta individuale: nome e cognome del titolare, eventuale denominazione. */
  ragioneSociale: "[RAGIONE SOCIALE — es. Nome Cognome, ditta individuale]",
  titolare: "[NOME E COGNOME DEL TITOLARE]",
  sede: "[INDIRIZZO DELLA SEDE — via, numero, CAP, città, provincia]",
  piva: "[PARTITA IVA]",
  codiceFiscale: "[CODICE FISCALE DEL TITOLARE]",
  pec: "[PEC]",
  /** Iscrizione al Registro delle Imprese / REA, se presente. */
  rea: "[REA — es. PI-123456, oppure togliere se non presente]",
  email: "nerdnostalgiaita@gmail.com",
  /** Dove si trova il server Contabo: datacenter di Lauterbourg (verificato
   * dal percorso di rete, dicembre 2026; la sede legale di Contabo e' a Monaco). */
  paeseServer: "Francia (Lauterbourg), Unione Europea",
  /** Come si leggono i prezzi rispetto all'IVA, mostrato accanto a ogni
   * prezzo e totale ("Prezzo finale, …", "Totale da pagare, …"). Regime
   * forfettario: niente IVA in fattura. */
  notaIva: "senza IVA (regime forfettario, art. 1, commi 54-89, L. 190/2014)",
  /** Studio che tiene la contabilita' (riceve i dati delle vendite). */
  commercialista: "[NOME DELLO STUDIO DEL COMMERCIALISTA, o togliere se non c'è]",
} as const;

export const ePlaceholder = (v: string) => v.startsWith("[");

export function segnaposto(): string[] {
  return Object.entries(AZIENDA).filter(([, v]) => ePlaceholder(v)).map(([k]) => k);
}

/** Le voci del footer: ragione sociale, sede, P.IVA, REA, PEC, email. Il REA
 * si toglie lasciandolo vuoto. */
export function datiVenditore(): string[] {
  return [
    AZIENDA.ragioneSociale,
    `Sede: ${AZIENDA.sede}`,
    `P.IVA ${AZIENDA.piva}`,
    AZIENDA.rea ? `REA ${AZIENDA.rea}` : "",
    `PEC ${AZIENDA.pec}`,
    AZIENDA.email,
  ].filter(Boolean);
}
