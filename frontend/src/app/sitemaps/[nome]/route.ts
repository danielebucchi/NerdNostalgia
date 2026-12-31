import { PARTI, type Parte, urlset, voci, XML } from "@/lib/sitemap";

export const dynamic = "force-dynamic";

// /sitemaps/pagine.xml, /sitemaps/articoli.xml, /sitemaps/prezzi-carte.xml
export async function GET(_req: Request, { params }: { params: Promise<{ nome: string }> }) {
  const { nome } = await params;
  const parte = nome.replace(/\.xml$/, "") as Parte;
  if (!nome.endsWith(".xml") || !PARTI.includes(parte)) {
    return new Response("Not found", { status: 404 });
  }
  return new Response(urlset(await voci(parte)), { headers: XML });
}
