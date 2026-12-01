import { describe, it, expect } from "vitest";
import { conDettagli } from "@/lib/articleDetail";
import type { Article } from "@/lib/types";

const art = (extra: Partial<Article>) => ({ id: 910, title: "Pokémon · Quilava (IT, PO)", ...extra }) as Article;

describe("conDettagli", () => {
  it("dopo un'azione resta il titolo per Vinted caricato all'apertura", () => {
    const aperto = art({ vinted_title: "Quilava di Armonio 33 rivali predestinati IT pokemon" });
    const dopoSalvataggio = art({ vinted_status: "LISTED" } as Partial<Article>);
    expect(conDettagli(dopoSalvataggio, aperto).vinted_title).toBe(aperto.vinted_title);
  });

  it("un articolo diverso non eredita niente", () => {
    expect(conDettagli({ ...art({}), id: 1 } as Article, art({ vinted_title: "x" })).vinted_title).toBeUndefined();
  });

  it("se il server lo rimanda, vale quello nuovo", () => {
    expect(conDettagli(art({ vinted_title: "nuovo" }), art({ vinted_title: "vecchio" })).vinted_title).toBe("nuovo");
  });
});
