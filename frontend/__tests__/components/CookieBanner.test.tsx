import { describe, it, expect, vi, afterEach } from "vitest";
import { act, fireEvent, render, screen } from "@testing-library/react";

afterEach(() => {
  vi.unstubAllEnvs();
  vi.resetModules();
});

async function banner(gaId = "") {
  vi.stubEnv("NEXT_PUBLIC_GA_ID", gaId);
  vi.resetModules();
  const { CookieBanner } = await import("@/components/CookieBanner");
  const consent = await import("@/lib/consent");
  render(<CookieBanner />);
  return consent;
}

describe("CookieBanner senza strumenti non tecnici (oggi)", () => {
  it("e' solo un avviso: si chiude con la X e non si ripresenta", async () => {
    await banner();
    expect(screen.queryByRole("button", { name: "Accetta" })).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Chiudi l'avviso" }));
    expect(screen.queryByText(/Niente cookie di profilazione/)).not.toBeInTheDocument();
    expect(window.localStorage.getItem("nn:cookie-notice:v1")).toBe("1");
  });

  it("si riapre da Preferenze cookie", async () => {
    window.localStorage.setItem("nn:cookie-notice:v1", "1");
    const { apriPreferenze } = await banner();
    expect(screen.queryByText(/Niente cookie di profilazione/)).not.toBeInTheDocument();
    act(() => apriPreferenze());
    expect(screen.getByText(/Niente cookie di profilazione/)).toBeInTheDocument();
  });
});

describe("CookieBanner con Google Analytics configurato", () => {
  it("Rifiuta e Accetta hanno la stessa evidenza", async () => {
    await banner("G-TEST");
    expect(screen.getByRole("button", { name: "Rifiuta" }).className)
      .toBe(screen.getByRole("button", { name: "Accetta" }).className);
  });

  it("la X vale come rifiuto, con data e versione salvate", async () => {
    const { leggiConsenso } = await banner("G-TEST");
    fireEvent.click(screen.getByRole("button", { name: /Chiudi e rifiuta/ }));
    const c = leggiConsenso()!;
    expect(c.scelte).toEqual({ statistiche: false });
    expect(c.versione).toContain("statistiche");
    expect(Date.parse(c.data)).not.toBeNaN();
  });

  it("anche Esc rifiuta", async () => {
    const { leggiConsenso } = await banner("G-TEST");
    fireEvent.keyDown(window, { key: "Escape" });
    expect(leggiConsenso()?.scelte.statistiche).toBe(false);
  });

  it("Personalizza permette di scegliere categoria per categoria, niente pre-spuntato", async () => {
    const { leggiConsenso } = await banner("G-TEST");
    fireEvent.click(screen.getByRole("button", { name: "Personalizza" }));
    const casella = screen.getByRole("checkbox", { name: /Statistiche/ });
    expect(casella).not.toBeChecked();
    fireEvent.click(casella);
    fireEvent.click(screen.getByRole("button", { name: "Salva le scelte" }));
    expect(leggiConsenso()?.scelte.statistiche).toBe(true);
  });
});

describe("ConConsenso", () => {
  it("non mostra lo script prima del consenso", async () => {
    vi.stubEnv("NEXT_PUBLIC_GA_ID", "G-TEST");
    vi.resetModules();
    const { ConConsenso } = await import("@/components/legal/ConConsenso");
    const { accettaTutto } = await import("@/lib/consent");
    render(<ConConsenso categoria="statistiche"><p>tracker</p></ConConsenso>);
    expect(screen.queryByText("tracker")).not.toBeInTheDocument();
    act(() => accettaTutto());
    expect(await screen.findByText("tracker")).toBeInTheDocument();
  });
});
