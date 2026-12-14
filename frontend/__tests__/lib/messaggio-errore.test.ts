import { describe, expect, it } from "vitest";
import { messaggioErrore } from "@/lib/api";

describe("messaggioErrore", () => {
  it("il carrello troppo lungo diventa una frase", () => {
    expect(messaggioErrore([{ type: "too_long", loc: ["body", "items"], ctx: { max_length: 80 } }]))
      .toBe("Puoi ordinare al massimo 80 articoli alla volta: dividi il carrello in due ordini.");
  });
  it("un campo sbagliato si nomina in italiano, e il testo del server passa com'e'", () => {
    expect(messaggioErrore([{ type: "string_too_short", loc: ["body", "ship_postal_code"] }])).toBe("Controlla il campo CAP.");
    expect(messaggioErrore("Articolo non disponibile")).toBe("Articolo non disponibile");
  });
});
