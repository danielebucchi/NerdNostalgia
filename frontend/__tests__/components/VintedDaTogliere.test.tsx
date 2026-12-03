import { describe, it, expect, vi } from "vitest";
import { fireEvent, render, screen } from "@testing-library/react";

const get = vi.fn();
const post = vi.fn();
vi.mock("@/lib/admin-api", () => ({ adminApi: { get: (...a: unknown[]) => get(...a), post: (...a: unknown[]) => post(...a) } }));

import { VintedDaTogliere } from "@/components/admin/VintedDaTogliere";

describe("VintedDaTogliere", () => {
  it("non si vede se non c'e' niente da togliere", async () => {
    get.mockResolvedValueOnce([]);
    const { container } = render(<VintedDaTogliere />);
    await new Promise((r) => setTimeout(r, 0));
    expect(container).toBeEmptyDOMElement();
  });

  it("mostra il link all'annuncio e toglie la riga con Fatto", async () => {
    get.mockResolvedValueOnce([{ id: 823, piattaforma: "vinted", title: "Venusaur Set Base", vinted_url: "https://www.vinted.it/items/1-v",
                                 image: null, sold_at: null, segnato_il: "2026-12-02T10:00:00" }]);
    post.mockResolvedValueOnce({ ok: true });
    render(<VintedDaTogliere />);
    expect(await screen.findByText("Venusaur Set Base")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /Vai su Vinted/ })).toHaveAttribute("href", "https://www.vinted.it/items/1-v");
    fireEvent.click(screen.getByRole("button", { name: /Fatto/ }));
    await vi.waitFor(() => expect(screen.queryByText("Venusaur Set Base")).not.toBeInTheDocument());
    expect(post).toHaveBeenCalledWith("/api/vinted/da-togliere/823/fatto?piattaforma=vinted");
  });
});
