import { describe, expect, it } from "vitest";
import { render, screen } from "@testing-library/react";
import { SchedaCarta } from "@/components/SchedaCarta";
import { whatsappShareUrl } from "@/components/ShareButtons";
import type { Article } from "@/lib/types";

const carta = {
  card_reverse: true,
  card_first_edition: false,
  card_details: {
    gioco: "Pokémon", nome: "Pikachu", numero: "005/025", espansione: "Scintille Folgoranti",
    espansione_en: "Surging Sparks", rarita: "Illustration Rare", lingua: "it", condizione: "Slightly Played",
  },
} as unknown as Article;

describe("SchedaCarta", () => {
  it("mostra i dati della carta, con la condizione in vetrina e il link alla guida", () => {
    render(<SchedaCarta article={carta} />);
    expect(screen.getByText("Scheda carta")).toBeInTheDocument();
    expect(screen.getByText("005/025")).toBeInTheDocument();
    expect(screen.getByText("(Surging Sparks)")).toBeInTheDocument();
    expect(screen.getByText("Italiano")).toBeInTheDocument();
    expect(screen.getByText("Reverse")).toBeInTheDocument();
    expect(screen.getByText(/Excellent/)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "cosa significa?" })).toHaveAttribute(
      "href", "/condizioni-carte#excellent");
  });

  it("non c'è per gli articoli che non sono carte", () => {
    const { container } = render(<SchedaCarta article={{ card_details: null } as unknown as Article} />);
    expect(container).toBeEmptyDOMElement();
  });
});

describe("whatsappShareUrl", () => {
  it("apre WhatsApp con titolo e link già scritti", () => {
    expect(whatsappShareUrl("Pikachu su NerdNostalgia", "https://nerdnostalgia.store/articles/4"))
      .toBe("https://wa.me/?text=Pikachu%20su%20NerdNostalgia%20https%3A%2F%2Fnerdnostalgia.store%2Farticles%2F4");
  });
});
