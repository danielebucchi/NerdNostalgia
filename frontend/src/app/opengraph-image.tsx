import { readFile } from "node:fs/promises";
import { join } from "node:path";
import { ImageResponse } from "next/og";
import { SITE_NAME } from "@/lib/seo";

/* L'immagine che si vede condividendo il sito (WhatsApp, Facebook,
 * Telegram) e che Google puo' usare: 1200x630, il formato che vogliono.
 * Prima era il logo quadrato, tagliato o rimpicciolito. Gli articoli hanno
 * la loro (la prima foto). Si genera una volta, in build. */

export const alt = `${SITE_NAME}: videogiochi retro, carte Pokémon e nerderie`;
export const size = { width: 1200, height: 630 };
export const contentType = "image/png";

export default async function Image() {
  const [logo, fredoka] = await Promise.all([
    readFile(join(process.cwd(), "public/logo.png")),
    readFile(join(process.cwd(), "node_modules/@fontsource/fredoka/files/fredoka-latin-700-normal.woff")),
  ]);
  const logoSrc = `data:image/png;base64,${logo.toString("base64")}`;

  return new ImageResponse(
    (
      <div
        style={{
          width: "100%", height: "100%", display: "flex", alignItems: "center", gap: 56, padding: "0 80px",
          background: "linear-gradient(135deg, #fff7ed 0%, #fde4ef 55%, #e9e0f8 100%)", fontFamily: "Fredoka",
        }}
      >
        {/* eslint-disable-next-line @next/next/no-img-element */}
        <img src={logoSrc} width={360} height={360} alt="" />
        <div style={{ display: "flex", flexDirection: "column", color: "#3d2a5c" }}>
          <div style={{ display: "flex", fontSize: 92, lineHeight: 1 }}>
            Nerd<span style={{ color: "#c32166" }}>Nostalgia</span>
          </div>
          <div style={{ fontSize: 44, marginTop: 24, lineHeight: 1.2, maxWidth: 640 }}>
            Videogiochi retro, carte Pokémon e nerderie
          </div>
          <div style={{ fontSize: 30, marginTop: 28, color: "#29735d" }}>
            Compro · Vendo · Valuto — spedizione in tutta Italia
          </div>
        </div>
      </div>
    ),
    { ...size, fonts: [{ name: "Fredoka", data: fredoka, weight: 700, style: "normal" }] },
  );
}
