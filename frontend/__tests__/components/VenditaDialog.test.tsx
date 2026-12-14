import { describe, expect, it, vi } from "vitest";
import { fireEvent, render, screen } from "@testing-library/react";
import { VenditaDialog } from "@/components/admin/VenditaDialog";

describe("VenditaDialog", () => {
  it("chiede dove e a quanto, col prezzo del sito gia' scritto", () => {
    const conferma = vi.fn();
    render(<VenditaDialog titolo="Lugia ex" prezzo={0.5} onConferma={conferma} onAnnulla={() => {}} />);
    expect(screen.getByLabelText("Prezzo di vendita")).toHaveValue("0.5");
    fireEvent.click(screen.getByLabelText("CardTrader"));
    fireEvent.change(screen.getByLabelText("Prezzo di vendita"), { target: { value: "0,90" } });
    fireEvent.click(screen.getByRole("button", { name: "Segna venduto" }));
    expect(conferma).toHaveBeenCalledWith("cardtrader", 0.9);
  });

  it("prezzo non valido: non si conferma", () => {
    render(<VenditaDialog titolo="x" prezzo={null} onConferma={() => {}} onAnnulla={() => {}} />);
    fireEvent.change(screen.getByLabelText("Prezzo di vendita"), { target: { value: "abc" } });
    expect(screen.getByRole("button", { name: "Segna venduto" })).toBeDisabled();
  });
});
