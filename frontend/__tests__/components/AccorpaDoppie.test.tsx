import { describe, expect, it, vi, beforeEach } from "vitest";
import { fireEvent, render, screen } from "@testing-library/react";

const api = vi.hoisted(() => ({ carteDoppie: vi.fn(), accorpaCarte: vi.fn() }));
vi.mock("@/lib/card-scanner", () => api);

import { AccorpaDoppie } from "@/components/admin/AccorpaDoppie";

const gruppo = {
  nome: "Potion",
  dettagli: "Base Set · 94 · IT · Poor",
  carte: [
    { id: 49, quantity: 1, canali: ["sito", "cardtrader"], bloccata: "" },
    { id: 60, quantity: 2, canali: ["sito"], bloccata: "" },
  ],
};

beforeEach(() => vi.clearAllMocks());

describe("AccorpaDoppie", () => {
  it("accorpa un gruppo con gli id di tutte le copie e dice il risultato", async () => {
    api.carteDoppie.mockResolvedValue([gruppo]);
    api.accorpaCarte.mockResolvedValue({ card_id: 49, quantity: 3, accorpate: [60], canali: ["cardtrader", "sito"], avvisi: {} });
    const chiudi = vi.fn();
    render(<AccorpaDoppie onChiudi={chiudi} />);
    fireEvent.click(await screen.findByRole("button", { name: "Accorpa in una da 3" }));
    expect(await screen.findByText(/Una carta da 3/)).toBeInTheDocument();
    expect(api.accorpaCarte).toHaveBeenCalledWith([49, 60]);
    fireEvent.click(screen.getByRole("button", { name: "Chiudi" }));
    expect(chiudi).toHaveBeenCalledWith(true);
  });

  it("non lascia accorpare un gruppo con una copia bloccata", async () => {
    api.carteDoppie.mockResolvedValue([{ ...gruppo, carte: [gruppo.carte[0], { ...gruppo.carte[1], bloccata: "ha un ordine in attesa sul sito" }] }]);
    render(<AccorpaDoppie onChiudi={() => {}} />);
    expect(await screen.findByRole("button", { name: "Accorpa in una da 3" })).toBeDisabled();
    expect(screen.getByText(/ordine in attesa/)).toBeInTheDocument();
  });

  it("senza gruppi lo dice", async () => {
    api.carteDoppie.mockResolvedValue([]);
    render(<AccorpaDoppie onChiudi={() => {}} />);
    expect(await screen.findByText(/Nessuna carta da accorpare/)).toBeInTheDocument();
  });
});
