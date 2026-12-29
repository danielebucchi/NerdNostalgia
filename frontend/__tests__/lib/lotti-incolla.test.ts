import { describe, expect, it } from "vitest";
import { parseBulkText } from "@/lib/lotti-incolla";
import type { Category } from "@/lib/types";

const categorie = [{ id: 9, name: "Giochi" }, { id: 11, name: "Console" }] as unknown as Category[];

describe("righe incollate di un lotto", () => {
  it("punto e virgola, intestazione saltata, categoria per nome e codice nelle note", () => {
    const righe = parseBulkText(
      "Titolo;Categoria;Costo;Listino;Qty;Collezione;Numero;Note\n"
      + "World Cup 98 Coppa del Mondo PlayStation;Giochi;;;1;;;SLES-01268\n"
      + "Shark Tale GameCube;giochi;2,50;;2;;;\n"
      + "\n"
      + "Pad strano;Accessori varie;;;;;;",
      categorie,
    );
    expect(righe).toHaveLength(3);
    expect(righe[0]).toMatchObject({ title: "World Cup 98 Coppa del Mondo PlayStation", category_id: 9,
      notes: "SLES-01268", quantity: 1, cost: null });
    expect(righe[1]).toMatchObject({ category_id: 9, cost: 2.5, quantity: 2 });
    expect(righe[2]).toMatchObject({ category_id: null, category_hint: "Accessori varie" });
  });

  it("anche solo i titoli, uno per riga", () => {
    expect(parseBulkText("Zelda\nMario", categorie).map((r) => r.title)).toEqual(["Zelda", "Mario"]);
  });
});
