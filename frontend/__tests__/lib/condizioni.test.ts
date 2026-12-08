import { describe, expect, it } from "vitest";

import { condizioneVetrina, testoVetrina } from "@/lib/condizioni";

describe("condizioni in vetrina", () => {
  it("Slightly Played si mostra come Excellent, le altre restano", () => {
    expect(condizioneVetrina("Slightly Played")).toBe("Excellent");
    expect(condizioneVetrina("Near Mint")).toBe("Near Mint");
  });

  it("anche nelle descrizioni vecchie scritte a mano, in ogni forma", () => {
    expect(testoVetrina("Charizard holo\nCondizione: Slightly Played")).toBe("Charizard holo\nCondizione: Excellent");
    expect(testoVetrina("carta slightly played, ottima")).toBe("carta Excellent, ottima");
    expect(testoVetrina("Slightly-played")).toBe("Excellent");
    expect(testoVetrina("Near Mint")).toBe("Near Mint");
  });
});
