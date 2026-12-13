import { describe, expect, it } from "vitest";
import { fireEvent, render, screen } from "@testing-library/react";
import { CarteDelSet } from "@/components/guida/CarteDelSet";
import type { GuideCard } from "@/lib/price-guide";

const carta = (number: string, name: string, name_en: string, disponibile = false) => ({
  slug: `${number}-${name}`, set_slug: "set-base", set_name: "Set Base", number, name, name_en,
  image: null, min_price: 1, offers: 1, buy_offer: null,
  available: disponibile ? { id: 1, title: name, price: 2, image: null, condition: "NM", language: "it" } : null,
}) as unknown as GuideCard;

const carte = [carta("004", "Charizard", "Charizard", true), carta("065", "Staryu", "Staryu"),
  carta("093", "Ventata", "Gust of Wind", true)];
const nomi = () => screen.queryAllByRole("link").map((l) => l.textContent ?? "");

describe("CarteDelSet", () => {
  it("cerca per nome italiano o inglese e per numero", () => {
    render(<CarteDelSet carte={carte} />);
    const cerca = screen.getByRole("searchbox", { name: "Cerca una carta" });
    fireEvent.change(cerca, { target: { value: "gust" } });
    expect(nomi()).toEqual([expect.stringContaining("Ventata")]);
    fireEvent.change(cerca, { target: { value: "65" } });
    expect(nomi()).toEqual([expect.stringContaining("Staryu")]);
    fireEvent.change(cerca, { target: { value: "#004" } });
    expect(nomi()).toEqual([expect.stringContaining("Charizard")]);
    fireEvent.change(cerca, { target: { value: "mewtwo" } });
    expect(screen.getByText("Nessuna carta trovata.")).toBeInTheDocument();
  });

  it("mostra solo le carte disponibili da noi", () => {
    render(<CarteDelSet carte={carte} />);
    fireEvent.click(screen.getByRole("checkbox", { name: /Solo disponibili da noi \(2\)/ }));
    expect(nomi()).toHaveLength(2);
    expect(nomi().join()).not.toContain("Staryu");
  });
});
