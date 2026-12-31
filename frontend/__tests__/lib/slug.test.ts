import { describe, expect, it } from "vitest";
import { articleId, articlePath, slugify } from "@/lib/slug";

describe("indirizzi degli articoli", () => {
  it("toglie accenti e segni", () => {
    expect(slugify("PlayStation 3 · Need for Speed The Run (PAL, completo)"))
      .toBe("playstation-3-need-for-speed-the-run-pal-completo");
    expect(slugify("Pokémon Oro — Game Boy Color")).toBe("pokemon-oro-game-boy-color");
  });
  it("mette il numero davanti al nome", () => {
    expect(articlePath({ id: 1599, title: "Super Amo 103 Neo Genesis" })).toBe("/articles/1599-super-amo-103-neo-genesis");
    expect(articlePath({ id: 7, title: "··" })).toBe("/articles/7");
  });
  it("legge il numero anche dai vecchi link", () => {
    expect(articleId("1599-super-amo")).toBe(1599);
    expect(articleId("1599")).toBe(1599);
    expect(articleId("super-amo")).toBeNull();
  });
});
