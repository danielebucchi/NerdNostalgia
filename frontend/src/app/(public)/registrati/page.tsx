"use client";

import Link from "next/link";
import { PasswordInput } from "@/components/PasswordInput";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { registerCustomer } from "@/lib/customer-auth";
import { NotaPrivacy } from "@/components/legal/NotaPrivacy";
import { CONSENSI } from "@/lib/legal";

export default function RegistratiPage() {
  const router = useRouter();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [fullName, setFullName] = useState("");
  // Spunta separata e spenta di default: il consenso promozionale non può
  // essere una conseguenza dell'iscrizione, deve essere una scelta a parte.
  const [consent, setConsent] = useState(false);
  const [quattordici, setQuattordici] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await registerCustomer({
        email: email.trim(),
        password,
        full_name: fullName.trim() || undefined,
        marketing_consent: consent,
        age_confirmed: quattordici,
        ...(consent ? { consent_text: CONSENSI.marketing.testo, consent_version: CONSENSI.marketing.versione } : {}),
      });
      router.push("/profilo");
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
      setBusy(false);
    }
  }

  return (
    <article className="max-w-md mx-auto">
      <h1 className="display text-3xl text-ink mb-2">Crea un profilo</h1>
      <p className="text-ink-soft text-sm mb-6 leading-relaxed">
        Serve per seguire gli ordini: vi troverà il codice di tracciamento
        delle spedizioni in corso e lo storico di quelli passati. Se ha già
        comprato come ospite con questa email, quegli ordini compariranno da
        soli.
      </p>

      <form onSubmit={handleSubmit} className="card p-6 space-y-4">
        {error && <p className="text-pink-ink text-sm">⚠ {error}</p>}

        <label className="block">
          <span className="text-xs font-bold uppercase tracking-wider text-ink-soft">
            Nome (facoltativo)
          </span>
          <input
            type="text"
            autoComplete="name"
            value={fullName}
            onChange={(e) => setFullName(e.target.value)}
            className="input mt-1"
          />
        </label>

        <label className="block">
          <span className="text-xs font-bold uppercase tracking-wider text-ink-soft">
            Email *
          </span>
          <input
            type="email"
            required
            autoComplete="email"
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            className="input mt-1"
          />
        </label>

        <label className="block">
          <span className="text-xs font-bold uppercase tracking-wider text-ink-soft">
            Password *
          </span>
          <PasswordInput
            required
            minLength={8}
            autoComplete="new-password"
            value={password}
            onChange={setPassword}
          />
          <span className="text-[11px] text-ink-soft">Almeno 8 caratteri.</span>
        </label>

        <label className="flex items-start gap-3 cursor-pointer text-sm leading-snug">
          <input
            type="checkbox"
            required
            checked={quattordici}
            onChange={(e) => setQuattordici(e.target.checked)}
            className="mt-0.5 w-5 h-5 flex-shrink-0 cursor-pointer"
          />
          <span>
            Dichiaro di avere almeno 14 anni. *
            <span className="block text-xs text-ink-soft mt-1">
              Sotto i 14 anni il profilo può crearlo solo un genitore, per Suo conto.
            </span>
          </span>
        </label>

        <label className="flex items-start gap-3 cursor-pointer rounded-xl bg-ink/4 ring-1 ring-ink/10 p-3">
          <input
            type="checkbox"
            checked={consent}
            onChange={(e) => setConsent(e.target.checked)}
            className="mt-0.5 w-5 h-5 flex-shrink-0 accent-pink-deep cursor-pointer"
          />
          <span className="text-sm leading-snug">
            {CONSENSI.marketing.testo}
            <span className="block text-xs text-ink-soft mt-1">Facoltativo: il profilo funziona anche senza.</span>
          </span>
        </label>

        <button
          type="submit"
          disabled={busy}
          className="btn btn-primary w-full text-base font-bold px-6 py-3"
        >
          {busy ? "Creo il profilo…" : "Crea il profilo"}
        </button>

        <p className="text-xs text-ink-soft text-center">
          Ha già un profilo?{" "}
          <Link href="/accedi" className="underline font-semibold">
            Accedi
          </Link>
        </p>
        <NotaPrivacy
          className="text-center"
          perche="Usiamo email e nome per il Suo profilo e lo storico degli ordini; le email promozionali solo se ha spuntato la casella."
        />
      </form>
    </article>
  );
}
