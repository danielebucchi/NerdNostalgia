"use client";
/**
 * Andamento del negozio: vendite per settimana e per canale, cosa c'è in
 * vendita, le categorie che vanno e quelle ferme, e i consigli articolo per
 * articolo (rinnovare su Vinted, ritoccare il prezzo, aggiungere foto...).
 * Lo stesso riepilogo arriva il lunedì mattina per email e su ntfy.
 */
import { useEffect, useState } from "react";
import Link from "next/link";
import { Bar, BarChart, CartesianGrid, Legend, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { AdminShell } from "@/components/admin/AdminShell";
import { adminApi } from "@/lib/admin-api";

type Canale = "vinted" | "sito" | "ebay" | "cardtrader" | "altro";

interface Settimana {
  settimana: string;
  totale: number;
  per_canale: Record<Canale, number>;
  incasso: number;
}

interface RigaArticolo {
  article_id: number;
  titolo: string;
  prezzo: number;
  foto: string | null;
  testo: string;
  link?: string | null;
  prezzo_proposto?: number;
}

interface Categoria {
  categoria: string;
  vendute_8_settimane: number;
  in_vendita: number;
  sell_through: number;
  giorni_medi_per_vendere: number | null;
}

interface Consiglio {
  tipo: string;
  titolo: string;
  spiegazione: string;
  totale: number;
  articoli?: RigaArticolo[];
  categorie?: Categoria[];
}

interface Andamento {
  generato: string;
  settimane: Settimana[];
  questa_settimana: Settimana | null;
  settimana_scorsa: Settimana | null;
  ultime_8_settimane: { vendute: number; quota_vinted: number | null; giorni_medi_per_vendere: number | null };
  in_vendita: {
    totale: number;
    su_vinted: number;
    su_ebay: number;
    su_cardtrader: number;
    eta_media_giorni: number | null;
    fermi_oltre_90_giorni: number;
    valore: number;
    preferiti_vinted: number;
    preferiti_vinted_7_giorni: number;
    senza_preferiti_vinted: number;
    ebay_viste_30_giorni: number;
    ebay_impressioni_30_giorni: number;
    ebay_letto: string | null;
  };
  categorie: Categoria[];
  consigli: Consiglio[];
  mancano: string[];
}

// Ordine fisso dei canali e colori validati (palette categorica, slot 1-4;
// "altro" in grigio neutro). Il colore segue il canale, mai la posizione.
const CANALI: { key: Canale; nome: string; colore: string }[] = [
  { key: "vinted", nome: "Vinted", colore: "#2a78d6" },
  { key: "sito", nome: "Sito", colore: "#eb6834" },
  { key: "ebay", nome: "eBay", colore: "#1baf7a" },
  { key: "cardtrader", nome: "CardTrader", colore: "#eda100" },
  { key: "altro", nome: "Altro / non noto", colore: "#9a9892" },
];
const SUPERFICIE = "#fffaf3";

const eur = (v: number) => `${v.toFixed(2).replace(".", ",")} €`;
const giornoMese = (iso: string) =>
  new Date(iso + "T00:00:00").toLocaleDateString("it-IT", { day: "numeric", month: "short" });

function Tile({ etichetta, valore, nota }: { etichetta: string; valore: string; nota?: string }) {
  return (
    <div className="card p-4">
      <span className="block text-[11px] font-bold uppercase tracking-wider text-ink-soft">{etichetta}</span>
      <span className="display text-2xl text-ink leading-tight">{valore}</span>
      {nota && <span className="block text-xs text-ink-soft mt-0.5">{nota}</span>}
    </div>
  );
}

export default function AndamentoPage() {
  const [dati, setDati] = useState<Andamento | null>(null);
  const [errore, setErrore] = useState<string | null>(null);
  const [tabella, setTabella] = useState(false);
  const [aperti, setAperti] = useState<Record<string, boolean>>({});
  const [traffico, setTraffico] = useState<string | null>(null);

  const carica = () =>
    adminApi.get<Andamento>("/api/andamento").then(setDati).catch((e) => setErrore(e instanceof Error ? e.message : String(e)));
  useEffect(() => {
    carica();
  }, []);

  const aggiornaEbay = async () => {
    setTraffico("Leggo le visite da eBay…");
    try {
      const r = await adminApi.post<{ aggiornati: number; saltato?: string }>("/api/andamento/ebay-traffico");
      setTraffico(r.saltato ? `Saltato: ${r.saltato}` : `Aggiornati ${r.aggiornati} articoli`);
      await carica();
    } catch (e) {
      setTraffico(e instanceof Error ? e.message : String(e));
    }
  };

  const s = dati?.settimana_scorsa;
  const q = dati?.questa_settimana;
  const u8 = dati?.ultime_8_settimane;
  const iv = dati?.in_vendita;
  const grafico = (dati?.settimane ?? []).map((w) => ({ label: giornoMese(w.settimana), ...w.per_canale, totale: w.totale }));

  return (
    <AdminShell>
      <h1 className="display text-3xl text-ink mb-1">Andamento</h1>
      <p className="text-ink-soft text-sm mb-6">
        Cosa si vende, dove e in quanto tempo, e cosa fare. Lo stesso riepilogo arriva il lunedì mattina per email e su ntfy.
      </p>
      {errore && <p className="text-pink-ink font-semibold">⚠ {errore}</p>}
      {!dati && !errore && <p className="text-ink-soft">Calcolo…</p>}

      {dati && (
        <div className="space-y-6">
          <div className="grid grid-cols-2 lg:grid-cols-3 xl:grid-cols-6 gap-3">
            <Tile etichetta="Settimana scorsa" valore={`${s?.totale ?? 0} vendute`} nota={eur(s?.incasso ?? 0)} />
            <Tile etichetta="Questa settimana" valore={`${q?.totale ?? 0} vendute`} nota={eur(q?.incasso ?? 0)} />
            <Tile etichetta="Ultime 8 settimane" valore={`${u8?.vendute ?? 0} vendute`}
              nota={[u8?.quota_vinted != null && `${u8.quota_vinted}% da Vinted`,
                u8?.giorni_medi_per_vendere != null && `in ${u8.giorni_medi_per_vendere} giorni in media`]
                .filter(Boolean).join(" · ")} />
            <Tile etichetta="In vendita" valore={`${iv?.totale ?? 0} articoli`}
              nota={`${eur(iv?.valore ?? 0)} · ${iv?.su_vinted ?? 0} su Vinted · età media ${iv?.eta_media_giorni ?? "—"} gg`} />
            <Tile etichetta="Preferiti Vinted" valore={`${iv?.preferiti_vinted ?? 0} ♥`}
              nota={`+${iv?.preferiti_vinted_7_giorni ?? 0} in 7 giorni · ${iv?.senza_preferiti_vinted ?? 0} annunci senza`} />
            <Tile etichetta="Visite eBay (30 gg)" valore={iv?.ebay_letto ? `${iv.ebay_viste_30_giorni}` : "—"}
              nota={iv?.ebay_letto ? `${iv.ebay_impressioni_30_giorni} impressioni · letto il ${giornoMese(iv.ebay_letto)}`
                : "non ancora lette"} />
          </div>

          <section className="card p-5">
            <div className="flex items-baseline justify-between gap-2 flex-wrap mb-3">
              <h2 className="display text-lg text-ink">Vendite per settimana</h2>
              <button type="button" className="text-xs underline text-ink-soft" onClick={() => setTabella((v) => !v)}>
                {tabella ? "mostra il grafico" : "mostra come tabella"}
              </button>
            </div>
            {tabella ? (
              <div className="overflow-x-auto">
                <table className="w-full text-sm">
                  <thead>
                    <tr className="text-left text-ink-soft">
                      <th className="py-1 pr-3 font-semibold">Settimana dal</th>
                      {CANALI.map((c) => <th key={c.key} className="py-1 pr-3 font-semibold text-right">{c.nome}</th>)}
                      <th className="py-1 pr-3 font-semibold text-right">Totale</th>
                      <th className="py-1 font-semibold text-right">Incasso</th>
                    </tr>
                  </thead>
                  <tbody>
                    {dati.settimane.map((w) => (
                      <tr key={w.settimana} className="border-t border-ink/10">
                        <td className="py-1 pr-3">{giornoMese(w.settimana)}</td>
                        {CANALI.map((c) => <td key={c.key} className="py-1 pr-3 text-right tabular-nums">{w.per_canale[c.key] || ""}</td>)}
                        <td className="py-1 pr-3 text-right tabular-nums font-semibold">{w.totale}</td>
                        <td className="py-1 text-right tabular-nums">{eur(w.incasso)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            ) : (
              <div className="h-72">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={grafico} margin={{ top: 8, right: 8, left: -12, bottom: 0 }}>
                    <CartesianGrid vertical={false} stroke="rgba(61,42,92,0.08)" />
                    <XAxis dataKey="label" tick={{ fontSize: 11, fill: "#6b5b8a" }} tickLine={false} axisLine={false} />
                    <YAxis allowDecimals={false} tick={{ fontSize: 11, fill: "#6b5b8a" }} tickLine={false} axisLine={false} />
                    <Tooltip
                      cursor={{ fill: "rgba(61,42,92,0.06)" }}
                      contentStyle={{ background: SUPERFICIE, border: "1px solid rgba(61,42,92,0.12)", borderRadius: 8, fontSize: 12 }}
                      formatter={(v, nome) => [v ?? 0, CANALI.find((c) => c.key === nome)?.nome ?? String(nome)]}
                    />
                    <Legend formatter={(v: string) => <span style={{ color: "#3d2a5c", fontSize: 12 }}>{CANALI.find((c) => c.key === v)?.nome ?? v}</span>} />
                    {CANALI.map((c, i) => (
                      <Bar key={c.key} dataKey={c.key} stackId="vendite" fill={c.colore} stroke={SUPERFICIE} strokeWidth={2}
                        maxBarSize={34} radius={i === CANALI.length - 1 ? [4, 4, 0, 0] : 0} />
                    ))}
                  </BarChart>
                </ResponsiveContainer>
              </div>
            )}
          </section>

          <section className="space-y-3">
            <h2 className="display text-lg text-ink">Consigli</h2>
            {dati.consigli.length === 0 && <p className="text-ink-soft text-sm">Niente da segnalare.</p>}
            {dati.consigli.map((c) => (
              <div key={c.tipo} className="card p-4">
                <button type="button" className="w-full flex items-start justify-between gap-3 text-left"
                  onClick={() => setAperti((a) => ({ ...a, [c.tipo]: !a[c.tipo] }))} aria-expanded={!!aperti[c.tipo]}>
                  <span>
                    <strong className="text-ink">{c.titolo}</strong>{" "}
                    <span className="chip text-xs">{c.totale}</span>
                    <span className="block text-sm text-ink-soft mt-0.5">{c.spiegazione}</span>
                  </span>
                  <span className="text-ink-soft">{aperti[c.tipo] ? "▴" : "▾"}</span>
                </button>
                {aperti[c.tipo] && c.articoli && (
                  <ul className="mt-3 divide-y divide-ink/5">
                    {c.articoli.map((a) => (
                      <li key={a.article_id} className="py-2 flex items-center gap-3 text-sm">
                        {a.foto && (
                          // eslint-disable-next-line @next/next/no-img-element
                          <img src={a.foto} alt="" className="w-10 h-10 rounded-lg object-cover flex-shrink-0" loading="lazy" />
                        )}
                        <span className="min-w-0 flex-1">
                          <Link href={`/admin/articles/${a.article_id}`} className="text-ink hover:underline block truncate">{a.titolo}</Link>
                          <span className="text-xs text-ink-soft">{a.testo}</span>
                        </span>
                        <span className="whitespace-nowrap text-ink tabular-nums">{eur(a.prezzo)}</span>
                        {a.link && (
                          <a href={a.link} target="_blank" rel="noreferrer" className="text-xs underline text-lilac-ink whitespace-nowrap">
                            Vinted ↗
                          </a>
                        )}
                      </li>
                    ))}
                    {c.totale > c.articoli.length && (
                      <li className="py-2 text-xs text-ink-soft">…e altri {c.totale - c.articoli.length}</li>
                    )}
                  </ul>
                )}
                {aperti[c.tipo] && c.categorie && (
                  <ul className="mt-3 text-sm space-y-1">
                    {c.categorie.map((k) => (
                      <li key={k.categoria} className="text-ink">
                        <strong>{k.categoria}</strong>: {k.vendute_8_settimane} vendute in 8 settimane, {k.in_vendita} in vendita
                        {k.giorni_medi_per_vendere != null && `, vendute in ${k.giorni_medi_per_vendere} giorni in media`}
                      </li>
                    ))}
                  </ul>
                )}
              </div>
            ))}
          </section>

          <section className="card p-5">
            <h2 className="display text-lg text-ink mb-3">Per categoria</h2>
            <div className="overflow-x-auto">
              <table className="w-full text-sm">
                <thead>
                  <tr className="text-left text-ink-soft">
                    <th className="py-1 pr-3 font-semibold">Categoria</th>
                    <th className="py-1 pr-3 font-semibold text-right">Vendute (8 sett.)</th>
                    <th className="py-1 pr-3 font-semibold text-right">In vendita</th>
                    <th className="py-1 pr-3 font-semibold text-right" title="Vendute / (vendute + in vendita)">Sell-through</th>
                    <th className="py-1 font-semibold text-right">Giorni per vendere</th>
                  </tr>
                </thead>
                <tbody>
                  {dati.categorie.map((k) => (
                    <tr key={k.categoria} className="border-t border-ink/10">
                      <td className="py-1 pr-3 text-ink">{k.categoria}</td>
                      <td className="py-1 pr-3 text-right tabular-nums">{k.vendute_8_settimane}</td>
                      <td className="py-1 pr-3 text-right tabular-nums">{k.in_vendita}</td>
                      <td className="py-1 pr-3 text-right tabular-nums">{k.sell_through}%</td>
                      <td className="py-1 text-right tabular-nums">{k.giorni_medi_per_vendere ?? "—"}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>

          {dati.mancano.length > 0 && (
            <p className="text-xs text-ink-soft">Non ancora nel conto: {dati.mancano.join("; ")}.</p>
          )}
          <p className="text-xs text-ink-soft">
            Le visite eBay si aggiornano ogni notte.{" "}
            <button type="button" onClick={aggiornaEbay} className="underline font-semibold text-ink">Aggiorna ora</button>
            {traffico && <span> — {traffico}</span>}
          </p>
        </div>
      )}
    </AdminShell>
  );
}
