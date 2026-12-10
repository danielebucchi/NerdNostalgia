import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

const getCatalog = vi.fn();
vi.mock("@/lib/api", async (orig) => ({
  ...(await orig<typeof import("@/lib/api")>()),
  getCatalog: (...a: unknown[]) => getCatalog(...a),
}));
vi.mock("@/components/ArticleCard", () => ({
  ArticleCard: ({ article }: { article: { title: string } }) => <div>{article.title}</div>,
}));

import { CatalogSection } from "@/components/CatalogSection";

const facets = {
  categories: { carte: { name: "Carte", count: 30 } }, total_all_categories: 30,
  subcategories: {}, total_all_subcategories: 0,
  conditions: { USED: 30 }, total_all_conditions: 30,
  brands: {}, total_all_brands: 30, price_min: 1, price_max: 40,
};
const pagina = (da: number, n: number) =>
  Array.from({ length: n }, (_, i) => ({ id: da + i, title: `Carta ${da + i}` }));

describe("CatalogSection", () => {
  beforeEach(() => getCatalog.mockReset());

  it("mostra la prima pagina del server e chiede la successiva", async () => {
    getCatalog.mockResolvedValue({ items: pagina(24, 6), total: 30, facets });
    render(<CatalogSection initial={{ items: pagina(0, 24), total: 30, facets } as never} />);
    expect(screen.getByText("Carta 0")).toBeInTheDocument();
    expect(getCatalog).not.toHaveBeenCalled(); // la prima pagina c'e' gia'

    await userEvent.click(screen.getByRole("button", { name: /Mostra altri \(6\)/ }));
    expect(getCatalog.mock.calls[0][0]).toMatchObject({ skip: 24, limit: 24 });
    expect(await screen.findByText("Carta 29")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Mostra altri/ })).not.toBeInTheDocument();
  });
});

describe("CatalogSection: filtri delle carte", () => {
  beforeEach(() => getCatalog.mockReset());

  it("scegliendo le carte compaiono espansione, stato, lingua e versione, e si mandano al server", async () => {
    const carte = {
      espansioni: { "Base Set": 2, Jungle: 1 },
      condizioni: { "Near Mint": 2, "Slightly Played": 1 },
      lingue: { it: 2, en: 1 },
      prima_edizione: 1,
      reverse: 0,
    };
    getCatalog.mockResolvedValue({ items: pagina(0, 3), total: 3, facets: { ...facets, carte } });
    window.localStorage.setItem("nn:catalog-filters-open:v2", "1");
    // jsdom non ha matchMedia (il pannello lo usa per il bottom-sheet da telefono)
    window.matchMedia = vi.fn(() => ({ matches: false }) as MediaQueryList);
    render(<CatalogSection initial={{ items: pagina(0, 24), total: 30, facets } as never} />);

    await userEvent.click(screen.getByRole("button", { name: /🃏 Carte Pokémon/ }));
    expect(await screen.findByRole("combobox", { name: "Espansione" })).toBeInTheDocument();
    // "Slightly Played" si mostra come "Excellent"
    expect(screen.getByRole("button", { name: /Excellent/ })).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: /Inglese/ }));
    await userEvent.click(screen.getByRole("button", { name: /1ª edizione/ }));
    // La ricerca parte dopo 250 ms dall'ultimo cambio
    await waitFor(() => expect(getCatalog.mock.calls.at(-1)![0])
      .toMatchObject({ category: "carte", lingua: "en", prima_edizione: true }));
    // Reverse a 0: niente pulsante
    expect(screen.queryByRole("button", { name: /^Reverse/ })).not.toBeInTheDocument();
  });
});
