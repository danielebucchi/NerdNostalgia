import { describe, expect, it, vi, beforeEach } from "vitest";
import { fireEvent, render, screen } from "@testing-library/react";

const api = vi.hoisted(() => ({ carteDoppie: vi.fn(), accorpaCarte: vi.fn() }));
vi.mock("@/lib/card-scanner", () => api);

import { AccorpaDoppie } from "@/components/admin/AccorpaDoppie";

const potion = {
  nome: "Potion",
  dettagli: "Base Set · 94 · IT · Poor",
  carte: [
    { id: 49, quantity: 1, canali: ["sito", "cardtrader"], bloccata: "" },
    { id: 60, quantity: 2, copie_luca: 1, canali: [], bloccata: "" },
  ],
};
const switchCarta = {
  nome: "Switch",
  dettagli: "Base Set · 95 · IT · Played",
  carte: [
    { id: 59, quantity: 1, canali: ["sito"], bloccata: "" },
    { id: 70, quantity: 1, canali: [], bloccata: "" },
  ],
};

beforeEach(() => vi.clearAllMocks());

describe("AccorpaDoppie", () => {
  it("mostra cosa diventa cosa e con un solo Ok accorpa tutti i gruppi", async () => {
    api.carteDoppie.mockResolvedValue([potion, switchCarta]);
    api.accorpaCarte.mockResolvedValue({ card_id: 1, quantity: 3, accorpate: [], canali: ["sito"], avvisi: {} });
    const chiudi = vi.fn();
    render(<AccorpaDoppie onChiudi={chiudi} />);
    expect(await screen.findByText("una da 3")).toBeInTheDocument();
    expect(screen.getByText("🃏 1 di Luca, 2 nostre")).toBeInTheDocument();
    expect(screen.queryByRole("checkbox")).not.toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Ok, accorpa (2)" }));
    expect(await screen.findAllByText(/✓ fatto/)).toHaveLength(2);
    expect(api.accorpaCarte.mock.calls).toEqual([[[49, 60]], [[59, 70]]]);
    fireEvent.click(screen.getByRole("button", { name: "Chiudi" }));
    expect(chiudi).toHaveBeenCalledWith(true);
  });

  it("salta i gruppi con una copia bloccata e lo dice", async () => {
    const bloccato = { ...switchCarta, carte: [switchCarta.carte[0], { ...switchCarta.carte[1], bloccata: "ha un ordine in attesa sul sito" }] };
    api.carteDoppie.mockResolvedValue([potion, bloccato]);
    api.accorpaCarte.mockResolvedValue({ card_id: 1, quantity: 3, accorpate: [], canali: [], avvisi: {} });
    render(<AccorpaDoppie onChiudi={() => {}} />);
    expect(await screen.findByText(/Si salta: ha un ordine in attesa/)).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Ok, accorpa (1)" }));
    await screen.findByText(/✓ fatto/);
    expect(api.accorpaCarte).toHaveBeenCalledTimes(1);
  });

  it("senza gruppi lo dice e basta chiudere", async () => {
    api.carteDoppie.mockResolvedValue([]);
    render(<AccorpaDoppie onChiudi={() => {}} />);
    expect(await screen.findByText(/Nessuna carta da accorpare/)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Chiudi" })).toBeInTheDocument();
  });
});
