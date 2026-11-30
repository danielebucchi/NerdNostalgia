"use client";

import Link from "next/link";
import { PasswordInput } from "@/components/PasswordInput";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { loginCustomer } from "@/lib/customer-auth";
import { NotaPrivacy } from "@/components/legal/NotaPrivacy";

export default function AccediPage() {
  const router = useRouter();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const user = await loginCustomer(email.trim(), password);
      // L'admin entra per sistemare il catalogo, non per vedere ordini suoi.
      router.push(user.role === "ADMIN" ? "/" : "/profilo");
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
      setBusy(false);
    }
  }

  return (
    <article className="max-w-md mx-auto">
      <h1 className="display text-3xl text-ink mb-2">Accedi</h1>
      <p className="text-ink-soft text-sm mb-6">
        Per consultare i Suoi ordini e seguire le spedizioni.
      </p>

      <form onSubmit={handleSubmit} className="card p-6 space-y-4">
        {error && <p className="text-pink-deep text-sm">⚠ {error}</p>}

        <label className="block">
          <span className="text-xs font-bold uppercase tracking-wider text-ink-soft">
            Email
          </span>
          {/* text e non email: l'admin entra con lo username */}
          <input
            type="text"
            inputMode="email"
            autoCapitalize="none"
            required
            autoComplete="username"
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            className="input mt-1"
          />
        </label>

        <label className="block">
          <span className="text-xs font-bold uppercase tracking-wider text-ink-soft">
            Password
          </span>
          <PasswordInput
            required
            autoComplete="current-password"
            value={password}
            onChange={setPassword}
          />
        </label>

        <p className="text-sm text-ink-soft -mt-1">
          <Link
            href="/password-dimenticata"
            className="underline hover:text-pink-deep"
          >
            Ha dimenticato la password?
          </Link>
        </p>

        <button
          type="submit"
          disabled={busy}
          className="btn btn-primary w-full text-base font-bold px-6 py-3"
        >
          {busy ? "Accedo…" : "Accedi"}
        </button>

        <p className="text-xs text-ink-soft text-center">
          Non ha un profilo?{" "}
          <Link href="/registrati" className="underline font-semibold">
            Crealo adesso
          </Link>
        </p>
        <NotaPrivacy className="text-center" perche="Usiamo email e password solo per farLa accedere." />
      </form>
    </article>
  );
}
