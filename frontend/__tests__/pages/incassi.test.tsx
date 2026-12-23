import { describe, expect, it, vi, beforeEach } from "vitest";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";

vi.mock("@/components/admin/AdminShell", () => ({ AdminShell: ({ children }: { children: React.ReactNode }) => <>{children}</> }));
const api = vi.hoisted(() => ({
  elencoIncassi: vi.fn(), correggiIncasso: vi.fn(), segnaIncassate: vi.fn(), segnaRegistrate: vi.fn(),
  scaricaCsvIncassi: vi.fn(), scaricaExcelIncassi: vi.fn(),
}));
vi.mock("@/lib/incassi", async (orig) => ({ ...(await orig<typeof import("@/lib/incassi")>()), ...api }));

import IncassiPage from "@/app/admin/incassi/page";

const riga = (id: number, titolo: string, prezzo: number, piattaforma = "vinted") => ({
  id, fonte: "carta", fonte_id: id, titolo, piattaforma, quantita: 1, data_vendita: "2026-12-03", prezzo,
  prezzo_confermato: piattaforma === "cardtrader",
  costo: 0, di_luca: false, incassato_il: null, registrato_il: null, atteso_il: "2026-12-24",
});

beforeEach(() => vi.clearAllMocks());

describe("Incassi", () => {
  it("spunto le vendite arrivate col bonifico e le segno incassate nel giorno scelto", async () => {
    api.elencoIncassi.mockResolvedValue([riga(1, "Charizard", 5), riga(2, "Pikachu", 2.5), riga(3, "Mew", 9, "cardtrader")]);
    api.segnaIncassate.mockResolvedValue({ aggiornate: 2 });
    render(<IncassiPage />);
    expect(await screen.findByText("Charizard")).toBeInTheDocument();
    fireEvent.change(screen.getByLabelText("Piattaforma", { selector: "select.\\!w-40" }), { target: { value: "vinted" } });
    fireEvent.click(screen.getByLabelText("Seleziona tutte"));
    expect(screen.getByText("7,50 €")).toBeInTheDocument();
    fireEvent.change(screen.getByLabelText("Giorno dell'incasso"), { target: { value: "2026-12-20" } });
    fireEvent.click(screen.getByRole("button", { name: /Incassate il 20\/12\/2026/ }));
    await waitFor(() => expect(api.segnaIncassate).toHaveBeenCalledWith([1, 2], "2026-12-20"));
  });

  it("il prezzo dell'offerta accettata si corregge sulla riga", async () => {
    api.elencoIncassi.mockResolvedValue([riga(1, "Charizard", 5)]);
    api.correggiIncasso.mockResolvedValue({ ...riga(1, "Charizard", 4) });
    render(<IncassiPage />);
    const prezzo = await screen.findByLabelText("Prezzo di vendita");
    fireEvent.change(prezzo, { target: { value: "4" } });
    fireEvent.blur(prezzo);
    await waitFor(() => expect(api.correggiIncasso).toHaveBeenCalledWith(1, { prezzo: 4 }));
  });

  it("la data dell'incasso si mette su una riga sola, e la riga lascia l'attesa", async () => {
    api.elencoIncassi.mockResolvedValue([riga(1, "Charizard", 5), riga(2, "Pikachu", 2)]);
    api.correggiIncasso.mockResolvedValue({ ...riga(1, "Charizard", 5), incassato_il: "2026-12-22" });
    render(<IncassiPage />);
    await screen.findByText("Charizard");
    fireEvent.change(screen.getAllByLabelText("Data dell'incasso")[0], { target: { value: "2026-12-22" } });
    await waitFor(() => expect(api.correggiIncasso).toHaveBeenCalledWith(1, { incassato_il: "2026-12-22" }));
    await waitFor(() => expect(screen.queryByText("Charizard")).not.toBeInTheDocument());
    expect(screen.getByText("Pikachu")).toBeInTheDocument();
  });

  it("scarica l'Excel della scheda aperta", async () => {
    api.elencoIncassi.mockResolvedValue([riga(1, "Charizard", 5)]);
    api.scaricaExcelIncassi.mockResolvedValue(undefined);
    render(<IncassiPage />);
    await screen.findByText("Charizard");
    fireEvent.click(screen.getByRole("button", { name: "⬇ Excel" }));
    expect(api.scaricaExcelIncassi).toHaveBeenCalledWith("attesa", "tutte");
  });

  it("solo le vendite di Luca: la lista, quanto va a lui e l'Excel filtrati", async () => {
    api.elencoIncassi.mockResolvedValue([
      { ...riga(1, "Charizard", 5), di_luca: true, costo: 3 },
      { ...riga(2, "Mew", 8), di_luca: true, costo: 0 },
      riga(3, "Pikachu", 2),
    ]);
    api.scaricaExcelIncassi.mockResolvedValue(undefined);
    render(<IncassiPage />);
    await screen.findByText("Pikachu");
    fireEvent.change(screen.getByLabelText("Di chi"), { target: { value: "solo" } });
    expect(screen.queryByText("Pikachu")).not.toBeInTheDocument();
    expect(screen.getByText(/2 vendite di Luca/)).toBeInTheDocument();
    expect(screen.getByText("13,00 €")).toBeInTheDocument();   // incassato
    expect(screen.getByText("3,00 €")).toBeInTheDocument();    // a Luca
    expect(screen.getByText(/1 senza la quota di Luca/)).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "⬇ Excel" }));
    expect(api.scaricaExcelIncassi).toHaveBeenCalledWith("attesa", "solo");
  });

  it("il prezzo esposto va confermato: avviso e ✓", async () => {
    api.elencoIncassi.mockResolvedValue([riga(1, "Charizard", 5), riga(2, "Mew", 9, "cardtrader")]);
    api.correggiIncasso.mockResolvedValue({ ...riga(1, "Charizard", 5), prezzo_confermato: true });
    render(<IncassiPage />);
    expect(await screen.findByText(/1 prezzo da confermare/)).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Conferma il prezzo" }));
    await waitFor(() => expect(api.correggiIncasso).toHaveBeenCalledWith(1, { conferma_prezzo: true }));
  });
});
