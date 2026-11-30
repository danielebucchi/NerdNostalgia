import type { Metadata } from "next";

export const metadata: Metadata = {
  title: "Recedi dal contratto",
  description: "Recesso online da un ordine NerdNostalgia, entro 14 giorni dalla consegna.",
  alternates: { canonical: "/recesso" },
};

export default function Layout({ children }: { children: React.ReactNode }) {
  return children;
}
