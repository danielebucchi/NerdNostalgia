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
    // "Slightly Played" a chi compra si mostra "Excellent"
    expect(screen.getByText("Excellent").closest("[aria-current]")).not.toBeNull();
    expect(screen.queryByText("Slightly Played")).not.toBeInTheDocument();
    expect(screen.getByText("Near Mint").closest("a")).toHaveAttribute("href", "/articles/1-moo-moo-milk-it-nm");
    expect(screen.getByText("Moderately Played").closest("a")).toHaveAttribute("href", "/articles/3-moo-moo-milk-it-mp");
  });

  it("una copia sola: niente selettore", () => {
    const { container } = render(<SceltaCondizione varianti={varianti.slice(0, 1)} attuale={1} />);
    expect(container).toBeEmptyDOMElement();
  });
});

describe("stessa carta in lingue diverse", () => {
  const lingue = [
    { id: 10, title: "Totodile (EN, EX)", price: 0.5, condition: "Slightly Played", language: "en" },
    { id: 11, title: "Totodile (IT, EX)", price: 0.5, condition: "Slightly Played", language: "it" },
  ];

  it("una scheda: la condizione comune e quante lingue", () => {
    render(<ArticleCard article={{
      id: 10, title: "Pokémon · Totodile · Neo Genesis 081 (EN, EX)", price: "0.50", currency: "EUR",
      status: "PUBLISHED", condition: "USED", images: [], category: { name: "Pokémon" },
      card_condition: "Slightly Played", card_language: "en", variants: lingue,
    } as never} />);
    expect(screen.getByText("Excellent · 2 lingue")).toBeInTheDocument();
  });

  it("nel selettore si sceglie anche la lingua", () => {
    render(<SceltaCondizione varianti={lingue} attuale={10} />);
    expect(screen.getByText("Condizione e lingua")).toBeInTheDocument();
    expect(screen.getByText("Italiano").closest("a")).toHaveAttribute("href", "/articles/11-totodile-it-ex");
    expect(screen.getByText("Inglese").closest("[aria-current]")).not.toBeNull();
  });
});

describe("stessa carta in versioni diverse", () => {
  const versioni = [
    { id: 20, title: "Typhlosion (IT, NM)", price: 4, condition: "Near Mint", language: "it", reverse: false, first_edition: false },
    { id: 21, title: "Typhlosion (IT, NM, 1ª ed.)", price: 12, condition: "Near Mint", language: "it", reverse: false, first_edition: true },
  ];

  it("si sceglie anche la versione", () => {
    render(<SceltaCondizione varianti={versioni} attuale={20} />);
    expect(screen.getByText("Condizione e versione")).toBeInTheDocument();
    expect(screen.getByText("Normale").closest("[aria-current]")).not.toBeNull();
    expect(screen.getByText("1ª edizione").closest("a")).toHaveAttribute("href", "/articles/21-typhlosion-it-nm-1a-ed");
  });
});
