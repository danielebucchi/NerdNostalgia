import { indice, XML } from "@/lib/sitemap";

// A ogni richiesta, non in build: l'indirizzo del sito (SITE_URL) e' quello
// dell'ambiente in cui gira.
export const dynamic = "force-dynamic";

// L'indice delle sitemap (lib/sitemap.ts): e' l'indirizzo inviato a Search Console.
export function GET() {
  return new Response(indice(), { headers: XML });
}
