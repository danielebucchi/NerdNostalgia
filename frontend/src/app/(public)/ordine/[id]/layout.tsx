import type { Metadata } from "next";

// La pagina di un ordine e' privata (si apre col codice nel link): fuori dai motori di ricerca.
export const metadata: Metadata = { title: "Il tuo ordine", robots: { index: false, follow: false } };

export default function Layout({ children }: { children: React.ReactNode }) {
  return children;
}
