/** @type {import('next').NextConfig} */
const nextConfig = {
  // Bundle minimale per Docker prod (richiesto da Dockerfile.prod)
  output: "standalone",
  // I file di public/ (logo, icone) Next li serve con max-age=0: riscaricati a
  // ogni visita. Non hanno l'hash nel nome, quindi una settimana e non un anno:
  // cambiando un'immagine, al massimo per qualche giorno si vede la vecchia.
  async headers() {
    const statici = ["/logo.png", "/logo.svg", "/logo-144.webp", "/logo-480.webp", "/whatsapp-48.webp",
      "/whatsapp.png", "/icon-192.png", "/icon-512.png", "/admin-icon-192.png", "/admin-icon-512.png",
      "/vinted.png", "/ebay.svg"];
    return statici.map((source) => ({
      source,
      headers: [{ key: "Cache-Control", value: "public, max-age=604800, stale-while-revalidate=86400" }],
    }));
  },
  images: {
    remotePatterns: [
      { protocol: "http", hostname: "localhost", port: "7373", pathname: "/static/**" },
      { protocol: "https", hostname: "**" },
    ],
  },
};

export default nextConfig;
