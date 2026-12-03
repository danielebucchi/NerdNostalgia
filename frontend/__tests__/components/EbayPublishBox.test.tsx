import { describe, it, expect, vi } from "vitest";
import { render, screen } from "@testing-library/react";

const get = vi.fn();
vi.mock("@/lib/admin-api", () => ({ adminApi: { get: (...a: unknown[]) => get(...a), post: vi.fn(), put: vi.fn(), delete: vi.fn() } }));

import { EbayPublishBox } from "@/components/admin/EbayPublishBox";
import type { Article } from "@/lib/types";

const anteprima = (extra: object) => ({
  price_eur: 20, price_suggested: 20, price_manual: false, category_id: null, category_name: null,
  category_chosen: false, title: "Super Mario 64 Nintendo 64", title_custom: false, listing_id: null, url: null,
  linked_by_hand: false, collection_card: false, collection_ebay_url: null, collection_ebay_variations: false, ...extra,
});
const articolo = { id: 7, title: "Super Mario 64 Nintendo 64", price: 20, status: "PUBLISHED" } as unknown as Article;

describe("EbayPublishBox", () => {
  it("senza categoria scelta non si pubblica e partono le proposte di eBay per il titolo", async () => {
    get.mockImplementation((url: string) => url.includes("/ebay/categories")
      ? Promise.resolve([{ id: "139973", name: "Videogiochi", path: "Videogiochi > Giochi" }])
      : Promise.resolve(anteprima({})));
    render(<EbayPublishBox article={articolo} onUpdated={() => {}} />);
    expect(await screen.findByRole("button", { name: "Scegli la categoria per pubblicare" })).toBeDisabled();
    expect(await screen.findByText(/Videogiochi > Giochi/)).toBeInTheDocument();
    expect(get).toHaveBeenCalledWith(expect.stringContaining("/api/articles/7/ebay/categories?q=Super%20Mario%2064"));
  });

  it("con la categoria scelta il pulsante e' attivo", async () => {
    get.mockReset();
    get.mockResolvedValue(anteprima({ category_chosen: true, category_id: "139973", category_name: "Videogiochi" }));
    render(<EbayPublishBox article={articolo} onUpdated={() => {}} />);
    expect(await screen.findByRole("button", { name: "Pubblica su eBay" })).toBeEnabled();
    expect(screen.getByText(/✓ Videogiochi \(139973\)/)).toBeInTheDocument();
  });
});
