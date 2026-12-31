import type { Metadata } from "next";
import { PAGINA_PRIVATA } from "@/lib/seo";

export const metadata: Metadata = PAGINA_PRIVATA;

export default function Layout({ children }: { children: React.ReactNode }) {
  return <>{children}</>;
}
