import type { Metadata } from "next";

export const metadata: Metadata = {
  title: "Cancella i miei dati",
  description: "Chieda la cancellazione dei Suoi dati personali direttamente dal sito.",
  alternates: { canonical: "/cancella-i-miei-dati" },
  robots: { index: false },
};

export default function Layout({ children }: { children: React.ReactNode }) {
  return children;
}
