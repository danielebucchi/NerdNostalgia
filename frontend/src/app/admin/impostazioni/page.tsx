"use client";

import { useEffect, useState } from "react";
import { AdminShell } from "@/components/admin/AdminShell";
import { adminApi } from "@/lib/admin-api";

interface SettingEntry {
  key: string;
  value: string;      // salvato ("" = usa default/fallback)
  effective: string;  // valore effettivo
  default: string;
  public: boolean;
  label: string;
  help: string | null;
  interna?: boolean;
}

export default function AdminSettingsPage() {
  const [entries, setEntries] = useState<SettingEntry[]>([]);
  const [draft, setDraft] = useState<Record<string, string>>({});
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [savedAt, setSavedAt] = useState<number | null>(null);

  useEffect(() => {
    adminApi
      .get<SettingEntry[]>("/api/settings/")
      .then((data) => {
        // Le "interne" si cambiano altrove (es. il menu da «Personalizza menu»).
        const visibili = data.filter((e) => !e.interna);
        setEntries(visibili);
        setDraft(Object.fromEntries(visibili.map((e) => [e.key, e.value])));
      })
      .catch((err) => setError(err instanceof Error ? err.message : String(err)))
      .finally(() => setLoading(false));
  }, []);

  const dirty = entries.some((e) => (draft[e.key] ?? "") !== e.value);

  async function handleSave() {
    setSaving(true);
    setError(null);
    try {
      const changed = Object.fromEntries(
        entries
          .filter((e) => (draft[e.key] ?? "") !== e.value)
          .map((e) => [e.key, draft[e.key] ?? ""]),
      );
      const updated = await adminApi.put<SettingEntry[]>("/api/settings/", {
        values: changed,
      });
      const visibili = updated.filter((e) => !e.interna);
      setEntries(visibili);
      setDraft(Object.fromEntries(visibili.map((e) => [e.key, e.value])));
      setSavedAt(Date.now());
      setTimeout(() => setSavedAt(null), 2500);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setSaving(false);
    }
  }

  return (
    <AdminShell>
      <div className="mb-5">
        <h1 className="display text-3xl text-ink">⚙️ Impostazioni</h1>
        <p className="text-sm text-ink-soft mt-1 max-w-2xl">
          Configurazione runtime del sito: i valori si applicano al prossimo
          caricamento di pagina, <strong>senza rebuild Docker</strong>. Campo
          vuoto = usa il default (mostrato sotto al campo).
        </p>
      </div>

      {error && (
        <div className="card p-4 mb-4 text-pink-ink font-semibold">⚠ {error}</div>
      )}

      <Newsletter />

      {loading ? (
        <div className="card p-10 text-center text-ink-soft">Caricamento…</div>
      ) : (
        <div className="card p-5 sm:p-6 max-w-3xl space-y-5">
          {entries.map((e) => (
            <label key={e.key} className="block">
              <span className="flex items-baseline gap-2 flex-wrap">
                <span className="text-sm font-bold text-ink">{e.label}</span>
                <code className="text-[10px] text-ink-soft">{e.key}</code>
                {e.public ? (
                  <span className="chip chip-mint text-[10px]" title="Letta dal sito pubblico senza login">
                    pubblica
                  </span>
                ) : (
                  <span className="chip chip-lilac text-[10px]" title="Visibile solo qui in admin">
                    admin
                  </span>
                )}
              </span>
              {e.key.startsWith("marketplace_footer") ? (
                <textarea
                  rows={3}
                  value={draft[e.key] ?? ""}
                  onChange={(ev) => setDraft((d) => ({ ...d, [e.key]: ev.target.value }))}
                  placeholder={e.default}
                  className="input mt-1.5 font-mono text-xs"
                  disabled={saving}
                />
              ) : (
                <input
                  type="text"
                  value={draft[e.key] ?? ""}
                  onChange={(ev) => setDraft((d) => ({ ...d, [e.key]: ev.target.value }))}
                  placeholder={e.default || "(vuoto)"}
                  className="input mt-1.5"
                  disabled={saving}
                />
              )}
              {e.help && (
                <span className="block text-xs text-ink-soft mt-1 leading-snug">
                  {e.help}
                </span>
              )}
            </label>
          ))}

          {/* Con modifiche in sospeso la barra resta in fondo allo schermo:
              il pulsante sta sotto tutte le impostazioni e non si vedeva, e
              una modifica non salvata sembrava presa. Su telefono sopra la
              barra di navigazione del pannello. */}
          <div className={
            "flex items-center gap-3 pt-2 border-t border-ink/10 " +
            (dirty ? "sticky bottom-16 md:bottom-0 z-10 -mx-5 px-5 sm:-mx-6 sm:px-6 py-3 bg-white/95 backdrop-blur shadow-[0_-4px_12px_rgba(0,0,0,0.06)]" : "")
          }>
            <button
              type="button"
              onClick={handleSave}
              disabled={saving || !dirty}
              className="btn btn-primary text-sm"
            >
              {saving ? "Salvataggio…" : "Salva impostazioni"}
            </button>
            {savedAt && (
              <span className="text-sm text-mint-ink font-semibold">✓ Salvate</span>
            )}
            {dirty && !savedAt && (
              <span className="text-xs font-semibold text-pink-ink">Modifiche non salvate</span>
            )}
          </div>
        </div>
      )}

      <style>{`
        .input {
          display: block;
          width: 100%;
          padding: 0.55rem 0.8rem;
          border: 1px solid rgba(61, 42, 92, 0.12);
          border-radius: 12px;
          background: #fffaf3;
          color: #3d2a5c;
          font-size: 0.92rem;
          outline: none;
        }
        .input:focus {
          box-shadow: 0 0 0 3px rgba(248, 168, 200, 0.45);
          border-color: #e879a8;
        }
      `}</style>
    </AdminShell>
  );
}


interface StatoNewsletter {
  enabled: boolean;
  last_sent: string | null;
  recipients: number;
  new_articles: number;
}

/** Newsletter dei nuovi arrivi: chi la riceve, cosa c'e' dentro, e
 *  l'anteprima che arriva solo all'admin. Si accende con l'impostazione
 *  "Newsletter settimanale dei nuovi arrivi" qui sotto. */
function Newsletter() {
  const [stato, setStato] = useState<StatoNewsletter | null>(null);
  const [nota, setNota] = useState<string | null>(null);
  const [invio, setInvio] = useState(false);
  useEffect(() => {
    adminApi.get<StatoNewsletter>("/api/newsletter/status").then(setStato).catch(() => setStato(null));
  }, []);
  if (!stato) return null;
  return (
    <div className="card p-5 sm:p-6 max-w-3xl mb-4">
      <h2 className="display text-lg text-ink mb-1">📬 Newsletter dei nuovi arrivi</h2>
      <p className="text-sm text-ink-soft">
        {stato.enabled ? "Accesa: parte il venerdì alle 18." : "Spenta: si accende dall'impostazione qui sotto."}{" "}
        La ricevono <strong>{stato.recipients}</strong> clienti con il consenso; questa settimana ci sono{" "}
        <strong>{stato.new_articles}</strong> nuovi arrivi.
        {stato.last_sent && <> Ultimo invio: {new Date(stato.last_sent).toLocaleString("it-IT")}.</>}
      </p>
      <div className="flex items-center gap-3 mt-3">
        <button type="button" className="btn btn-ghost text-sm" disabled={invio || !stato.new_articles}
          onClick={async () => {
            setInvio(true);
            setNota(null);
            try {
              const r = await adminApi.post<{ inviate: number; motivo?: string }>("/api/newsletter/preview");
              setNota(r.inviate ? "Anteprima inviata alla tua email." : r.motivo ?? "Non inviata.");
            } catch (e) {
              setNota(e instanceof Error ? e.message : String(e));
            } finally {
              setInvio(false);
            }
          }}>
          {invio ? "Invio…" : "✉️ Mandami l'anteprima"}
        </button>
        {nota && <span className="text-sm text-ink-soft">{nota}</span>}
      </div>
    </div>
  );
}
