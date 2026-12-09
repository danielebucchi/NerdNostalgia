import { describe, expect, it } from "vitest";

import { urlJpeg } from "@/lib/download";

describe("urlJpeg", () => {
  it("le foto del sito si chiedono al server in JPEG", () => {
    const foto = "https://api.nerdnostalgia.store/static/articles/1081/abc.webp";
    expect(urlJpeg(foto)).toBe(
      `https://api.nerdnostalgia.store/api/media/jpeg?url=${encodeURIComponent(foto)}`,
    );
  });

  it("le altre restano com'erano", () => {
    expect(urlJpeg("https://example.com/foto.jpg")).toBeNull();
    expect(urlJpeg("non un url")).toBeNull();
  });
});
