import { describe, expect, it, vi, beforeEach } from "vitest";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { AvvisamiCarta } from "@/components/AvvisamiCarta";

beforeEach(() => vi.restoreAllMocks());

describe("AvvisamiCarta", () => {
  it("iscrive l'email a quella carta solo col consenso", async () => {
    const fetchMock = vi.fn().mockResolvedValue({ ok: true, json: async () => ({ ok: true }) });
    vi.stubGlobal("fetch", fetchMock);
    render(<AvvisamiCarta blueprintId={4242} nome="Charizard Set Base #4" />);
    await userEvent.click(screen.getByRole("button", { name: /Avvisami quando arriva/ }));
    await userEvent.type(screen.getByLabelText("La Sua email"), "ash@example.com");
    const invia = screen.getByRole("button", { name: "Avvisami" });
    expect(invia).toBeDisabled();
    await userEvent.click(screen.getByRole("checkbox"));
    await userEvent.click(invia);
    expect(await screen.findByText(/Le scriviamo appena arriva Charizard/)).toBeInTheDocument();
    const corpo = JSON.parse(fetchMock.mock.calls[0][1].body);
    expect(fetchMock.mock.calls[0][0]).toMatch(/\/api\/alerts\/card$/);
    expect(corpo).toMatchObject({ email: "ash@example.com", blueprint_id: 4242, consent: true });
  });
});
