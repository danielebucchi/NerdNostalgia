import { describe, expect, it } from "vitest";
import { eUnaCarta, metodiDisponibili, spedizionePer } from "@/lib/shipping";

describe("carte in busta", () => {
  it("come il server: sole carte, fino a 20 carte e 50 €, non tracciata fino a 20 €", () => {
    expect(metodiDisponibili(true, 2, 6)).toEqual(["corriere", "busta_tracciata", "busta"]);
    expect(metodiDisponibili(true, 2, 25)).toEqual(["corriere", "busta_tracciata"]);
    expect(metodiDisponibili(true, 21, 10)).toEqual(["corriere"]);
    expect(metodiDisponibili(true, 1, 50.01)).toEqual(["corriere"]);
    expect(metodiDisponibili(false, 1, 5)).toEqual(["corriere"]);
  });

  it("costi", () => {
    expect(spedizionePer("busta", 6)).toBe(1.5);
    expect(spedizionePer("busta_tracciata", 6)).toBe(2.5);
    expect(spedizionePer("corriere", 6)).toBe(6.21);
    expect(spedizionePer("busta", 6, true)).toBe(0);
  });

  it("riconosce le carte dalla categoria", () => {
    expect(eUnaCarta({ category: { slug: "pokemon" }, parent_category: { slug: "carte" } })).toBe(true);
    expect(eUnaCarta({ category: { slug: "console" }, parent_category: { slug: "videogiochi" } })).toBe(false);
  });
});
