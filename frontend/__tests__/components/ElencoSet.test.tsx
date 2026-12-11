import { describe, expect, it } from "vitest";
import { fireEvent, render, screen } from "@testing-library/react";
import { ElencoSet } from "@/components/guida/ElencoSet";
import type { GuideSet } from "@/lib/price-guide";

const set = (slug: string, name: string, name_en: string, serie: string): GuideSet => ({
  slug, name, name_en, serie, release_date: "2024-11-08", card_count: 100, logo: null, cards_priced: 100, updated_at: null,
});
const sets = [
  set("scintille-folgoranti", "Scintille Folgoranti", "Surging Sparks", "Scarlatto e Violetto"),
  set("151", "151", "151", "Scarlatto e Violetto"),
  set("set-base", "Set Base", "Base Set", "Originale"),
];

describe("ElencoSet", () => {
  it("filtra i set per nome italiano o inglese, senza badare a maiuscole e accenti", () => {
    render(<ElencoSet sets={sets} />);
    expect(screen.getAllByRole("link")).toHaveLength(3);
    const cerca = screen.getByRole("searchbox", { name: "Cerca un set" });

    fireEvent.change(cerca, { target: { value: "scintille" } });
    expect(screen.getAllByRole("link").map((l) => l.textContent)).toEqual([expect.stringContaining("Scintille Folgoranti")]);

    fireEvent.change(cerca, { target: { value: "BASE SET" } });
    expect(screen.getByRole("link", { name: /Set Base/ })).toBeInTheDocument();
    expect(screen.queryByText("Scarlatto e Violetto")).not.toBeInTheDocument();

    fireEvent.change(cerca, { target: { value: "zzz" } });
    expect(screen.getByText("Nessun set con questo nome.")).toBeInTheDocument();
  });
});
