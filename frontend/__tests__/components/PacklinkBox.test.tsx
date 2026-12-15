import { describe, expect, it, vi } from "vitest";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { PacklinkBox } from "@/components/admin/PacklinkBox";

const ordine = {
  buyer_name: "Carlo Anelli", buyer_email: "carlo@example.it", buyer_phone: null,
  ship_street: "Via Roma 1", ship_postal_code: "57123", ship_city: "Livorno", ship_province: "LI",
  ship_country: "Italia", insured: true, subtotal: "61.90",
};

describe("PacklinkBox", () => {
  it("copia un campo alla volta, e tutto insieme", async () => {
    const scritti: string[] = [];
    Object.assign(navigator, { clipboard: { writeText: vi.fn(async (t: string) => { scritti.push(t); }) } });
    render(<PacklinkBox o={ordine} />);
    expect(screen.getByRole("link", { name: /Apri Packlink/ })).toHaveAttribute("href", "https://pro.packlink.it/private/shipments/new");
    fireEvent.click(screen.getByLabelText("Copia CAP"));
    await waitFor(() => expect(scritti).toEqual(["57123"]));
    expect(screen.getByLabelText("Copia Telefono")).toBeDisabled();       // non indicato
    fireEvent.click(screen.getByLabelText("Copia il valore assicurato"));
    await waitFor(() => expect(scritti[1]).toBe("61.90"));
    fireEvent.click(screen.getByRole("button", { name: /Copia tutto/ }));
    await waitFor(() => expect(scritti[2]).toContain("Nome: Carlo Anelli\nIndirizzo: Via Roma 1\nCAP: 57123"));
  });
});
