import Link from "next/link";

/* Accanto a ogni form che raccoglie dati: chi li tratta e dove leggere
   l'informativa (art. 13 GDPR). `perche'` dice in breve a cosa servono. */
export function NotaPrivacy({ perche, className = "" }: { perche: string; className?: string }) {
  return (
    <p className={`text-xs text-ink-soft leading-relaxed ${className}`}>
      {perche} Dettagli, conservazione e diritti nell&apos;{" "}
      <Link href="/privacy" target="_blank" className="text-ink font-semibold underline underline-offset-2">
        informativa privacy
      </Link>
      .
    </p>
  );
}
