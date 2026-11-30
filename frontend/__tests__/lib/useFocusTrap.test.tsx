import { describe, it, expect } from "vitest";
import { fireEvent, render, screen } from "@testing-library/react";
import { useRef, useState } from "react";
import { useFocusTrap } from "@/lib/useFocusTrap";

function Prova() {
  const [aperta, setAperta] = useState(false);
  const box = useRef<HTMLDivElement>(null);
  useFocusTrap(box, aperta);
  return (
    <>
      <button onClick={() => setAperta(true)}>Apri</button>
      {aperta && (
        <div ref={box} role="dialog">
          <button>Primo</button>
          <input aria-label="Campo" />
          <button onClick={() => setAperta(false)}>Chiudi</button>
        </div>
      )}
    </>
  );
}

// jsdom non calcola il layout: offsetParent e' sempre null. Per il test
// ogni elemento conta come visibile.
Object.defineProperty(HTMLElement.prototype, "offsetParent", { get() { return document.body; } });

describe("useFocusTrap", () => {
  it("porta il focus dentro, gira con Tab e lo restituisce alla chiusura", () => {
    render(<Prova />);
    const apri = screen.getByRole("button", { name: "Apri" });
    apri.focus();
    fireEvent.click(apri);
    expect(screen.getByRole("button", { name: "Primo" })).toHaveFocus();

    screen.getByRole("button", { name: "Chiudi" }).focus();
    fireEvent.keyDown(document, { key: "Tab" });
    expect(screen.getByRole("button", { name: "Primo" })).toHaveFocus();
    fireEvent.keyDown(document, { key: "Tab", shiftKey: true });
    expect(screen.getByRole("button", { name: "Chiudi" })).toHaveFocus();

    fireEvent.click(screen.getByRole("button", { name: "Chiudi" }));
    expect(apri).toHaveFocus();
  });
});
