import { describe, expect, it, vi, afterEach, beforeEach } from "vitest";
import { act, render } from "@testing-library/react";
import { CardImageCarousel } from "@/components/CardImageCarousel";

const foto = ["/a.thumb.webp", "/b.thumb.webp", "/c.thumb.webp"];

// jsdom non ha matchMedia: nessuna preferenza di movimento ridotto.
beforeEach(() => {
  window.matchMedia = ((q: string) => ({ matches: false, media: q, addEventListener() {}, removeEventListener() {} })) as never;
});
afterEach(() => vi.unstubAllGlobals());

describe("CardImageCarousel", () => {
  it("tiene caricate solo la foto mostrata e la prossima", () => {
    const { container } = render(<CardImageCarousel images={foto} alt="Charizard" />);
    expect([...container.querySelectorAll("img")].map((i) => i.getAttribute("src"))).toEqual(["/a.thumb.webp", "/b.thumb.webp"]);
  });

  it("gira solo con la card sullo schermo", () => {
    vi.useFakeTimers();
    let avvisa: (e: { isIntersecting: boolean }[]) => void = () => {};
    vi.stubGlobal("IntersectionObserver", class {
      constructor(cb: typeof avvisa) { avvisa = cb; }
      observe() {}
      disconnect() {}
    });
    const { container } = render(<CardImageCarousel images={foto} alt="Charizard" intervalMs={1000} />);
    const mostrata = () => [...container.querySelectorAll("img")].find((i) => i.style.opacity === "1")?.getAttribute("src");
    act(() => { vi.advanceTimersByTime(3000); });
    expect(mostrata()).toBe("/a.thumb.webp");          // fuori schermo: ferma
    act(() => { avvisa([{ isIntersecting: true }]); });
    act(() => { vi.advanceTimersByTime(1000); });
    expect(mostrata()).toBe("/b.thumb.webp");
    vi.useRealTimers();
  });
});
