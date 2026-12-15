import { beforeEach, describe, expect, it, vi } from "vitest";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
const api = vi.hoisted(() => ({ get: vi.fn(), post: vi.fn() }));
vi.mock("@/lib/admin-api", () => ({ adminApi: api }));

import { dimenticaConfigPacklink, PacklinkBox } from "@/components/admin/PacklinkBox";

const ordine = {
  buyer_name: "Carlo Anelli", buyer_email: "carlo@example.it", buyer_phone: null,
  ship_street: "Via Roma 1", ship_postal_code: "57123", ship_city: "Livorno", ship_province: "LI",
  ship_country: "Italia", insured: true, subtotal: "61.90",
};

beforeEach(() => dimenticaConfigPacklink());

describe("PacklinkBox", () => {
  it("copia un campo alla volta, e tutto insieme", async () => {
    api.get.mockResolvedValue({ configured: false, link: "", pacchi: [] });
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

  it("con la chiave configurata crea la spedizione su Packlink", async () => {
    api.get.mockResolvedValue({ configured: true, link: "https://pro.packlink.it/private/shipments",
      pacchi: [{ id: "standard", nome: "Pacco standard", peso: 0.5, misure: "20×10×10 cm" }] });
    api.post.mockResolvedValue({ packlink_reference: "IT2026AB1234" });
    render(<PacklinkBox o={{ ...ordine, id: 8, status: "PAID" }} />);
    fireEvent.click(await screen.findByRole("button", { name: /Manda a Packlink/ }));
    await waitFor(() => expect(api.post).toHaveBeenCalledWith("/api/orders/8/packlink", { pacco: "standard" }));
    expect(await screen.findByText("IT2026AB1234")).toBeInTheDocument();
  });
});
