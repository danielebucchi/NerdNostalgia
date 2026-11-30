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
  /** Dove si trova il server Contabo (es. Germania, Norimberga). */
  paeseServer: "[PAESE DEL DATACENTER CONTABO]",
  /** Studio che tiene la contabilita' (riceve i dati delle vendite). */
  commercialista: "[NOME DELLO STUDIO DEL COMMERCIALISTA, o togliere se non c'è]",
} as const;

export const ePlaceholder = (v: string) => v.startsWith("[");

export function segnaposto(): string[] {
  return Object.entries(AZIENDA).filter(([, v]) => ePlaceholder(v)).map(([k]) => k);
}
