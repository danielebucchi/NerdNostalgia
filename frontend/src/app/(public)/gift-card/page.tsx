import type { Metadata } from "next";
import { GiftCardForm } from "@/components/GiftCardForm";

export const metadata: Metadata = {
  title: "Gift card",
  description:
    "Regala una gift card NerdNostalgia: da 10 a 500 €, arriva per email con il tuo messaggio, anche nel " +
    "giorno che scegli. Vale un anno e si spende anche in più ordini.",
  alternates: { canonical: "/gift-card" },
  openGraph: {
    title: "Gift card — NerdNostalgia",
    description: "Una gift card per videogiochi retro e carte Pokémon, per email, con il tuo messaggio.",
    url: "/gift-card",
  },
};

export default function GiftCardPage() {
  return (
    <section className="max-w-2xl mx-auto">
      <div className="hero-blob p-6 sm:p-10 mb-8 text-center">
        <span className="chip chip-mint mb-4 inline-flex">Gift card</span>
        <h1 className="display text-3xl sm:text-4xl md:text-5xl text-ink leading-tight">
          Regala un pezzo di <span className="text-pink-ink">nostalgia</span> 🎁
        </h1>
        <p className="text-ink-soft text-base sm:text-lg max-w-xl mx-auto mt-4">
          Scegli l&apos;importo e a chi mandarla: arriva per email con il tuo messaggio, subito o nel giorno che
          scegli. Vale un anno e si spende anche in più ordini, finché non finisce.
        </p>
      </div>
      <GiftCardForm />
    </section>
  );
}
