import { describe, expect, it } from "vitest";
import { dettagliCarta, titoloScheda } from "@/lib/titoli";

const pokemon = { id: 4, name: "Pokémon", slug: "pokemon", parent_id: 1, display_order: 10 };

describe("titoloScheda", () => {
  it("toglie il gioco davanti e la parentesi finale delle carte", () => {
    expect(
      titoloScheda({ title: "Pokémon · Dusclops · EX Sandstorm 004 (EN, PO)", category: pokemon, card_language: "en" }),
    ).toBe("Dusclops · EX Sandstorm 004");
  });

  it("toglie anche una parentesi tagliata dal limite di lunghezza", () => {
    expect(
      titoloScheda({ title: "Pokémon · Multi Energy · EX RossoFuoco 103/112 (IT, MP, ", category: pokemon, card_language: "it" }),
    ).toBe("Multi Energy · EX RossoFuoco 103/112");
  });

  it("nei titoli nuovi toglie lingua, condizione e segni in coda", () => {
    expect(
      titoloScheda({
        title: "Pokémon · Charizard – 004/102 – Set Base – Italiano – Excellent – 1ª ed. – Reverse",
        category: pokemon, card_language: "it",
      }),
    ).toBe("Charizard – 004/102 – Set Base");
    // Nome e numero restano anche senza espansione
    expect(
      titoloScheda({ title: "Pokémon · Mew – 151 – Inglese", category: pokemon, card_language: "en" }),
    ).toBe("Mew – 151");
  });

  it("lascia stare i titoli scritti a mano", () => {
    const t = "Umbreon prime 86/90 HGSS undaunted (holo) ita pokemon";
    expect(titoloScheda({ title: t, category: pokemon, card_language: null })).toBe(t);
  });
});

describe("dettagliCarta", () => {
  it("dice condizione e lingua in chiaro", () => {
    expect(
      dettagliCarta({ card_condition: "Poor", card_language: "en", card_reverse: true, card_first_edition: false }),
    ).toEqual(["Poor", "Inglese", "Reverse"]);
  });
});
