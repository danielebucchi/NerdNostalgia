import { describe, it, expect, vi } from "vitest";
import { render, screen } from "@testing-library/react";

vi.mock("@/components/CardImageCarousel", () => ({ CardImageCarousel: () => null }));
vi.mock("@/components/CartButton", () => ({ CartButton: () => <button>carrello</button> }));
vi.mock("@/components/WishlistButton", () => ({ WishlistButton: () => null }));

import { ArticleCard } from "@/components/ArticleCard";
import { SceltaCondizione } from "@/components/SceltaCondizione";

const varianti = [
  { id: 1, title: "Moo-Moo Milk (IT, NM)", price: 5, condition: "Near Mint", language: "it" },
  { id: 2, title: "Moo-Moo Milk (IT, EX)", price: 3, condition: "Slightly Played", language: "it" },
  { id: 3, title: "Moo-Moo Milk (IT, MP)", price: 2, condition: "Moderately Played", language: "it" },
];

describe("carte uguali in piu' condizioni", () => {
  it("nel catalogo sono una scheda: quante condizioni e il prezzo piu' basso, niente carrello", () => {
    render(<ArticleCard article={{
      id: 2, title: "Pokémon · Moo-Moo Milk · Neo Genesis 101 (IT, EX)", price: "3.00", currency: "EUR",
      status: "PUBLISHED", condition: "USED", images: [], category: { name: "Pokémon" },
      card_condition: "Slightly Played", card_language: "it", variants: varianti,
    } as never} />);
    expect(screen.getByText(/3 condizioni/)).toBeInTheDocument();
    expect(screen.getByText("2,00 €")).toBeInTheDocument();
    expect(screen.queryByText("carrello")).not.toBeInTheDocument();
  });

  it("nella pagina si sceglie la condizione: ognuna porta al suo articolo", () => {
    render(<SceltaCondizione varianti={varianti} attuale={2} />);
    expect(screen.getByText("Slightly Played").closest("[aria-current]")).not.toBeNull();
    expect(screen.getByText("Near Mint").closest("a")).toHaveAttribute("href", "/articles/1-moo-moo-milk-it-nm");
    expect(screen.getByText("Moderately Played").closest("a")).toHaveAttribute("href", "/articles/3-moo-moo-milk-it-mp");
  });

  it("una copia sola: niente selettore", () => {
    const { container } = render(<SceltaCondizione varianti={varianti.slice(0, 1)} attuale={1} />);
    expect(container).toBeEmptyDOMElement();
  });
});
