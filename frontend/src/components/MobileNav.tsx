"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import { AlertBell } from "@/components/AlertBell";
import { CartNavLink } from "@/components/CartNavLink";
import { SearchBox } from "@/components/SearchBox";
import { useIsAdmin } from "@/lib/auth-store";
import { useCustomer } from "@/lib/customer-auth";
import { useWishlist } from "@/lib/useWishlist";

/* Header da telefono su una riga sola: ricerca, carrello e menù.
 *
 * Prima c'erano campanella, cuore, Accedi e Scrivi in fila più la barra di
 * ricerca sotto: 115 px fissi in cima, un terzo dello schermo con la striscia
 * promozionale, e "Scrivi" tagliato. Ora la ricerca si apre dalla lente e il
 * resto sta nel menù; il carrello resta fuori, è la strada per comprare. */
export function MobileNav() {
  const [cerca, setCerca] = useState(false);
  const [menu, setMenu] = useState(false);
  const [campanella, setCampanella] = useState(false);
  const pathname = usePathname();
  const box = useRef<HTMLDivElement>(null);
  const { count, hydrated } = useWishlist();

  // Cambiando pagina menù e ricerca si chiudono: restare aperti sopra la
  // pagina nuova coprirebbe proprio quello che si è scelto di vedere.
  useEffect(() => {
    setMenu(false);
    setCerca(false);
  }, [pathname]);

  useEffect(() => {
    if (!menu) return;
    function fuori(e: MouseEvent) {
      if (box.current && !box.current.contains(e.target as Node)) setMenu(false);
    }
    function esc(e: KeyboardEvent) {
      if (e.key === "Escape") setMenu(false);
    }
    document.addEventListener("mousedown", fuori);
    document.addEventListener("keydown", esc);
    return () => {
      document.removeEventListener("mousedown", fuori);
      document.removeEventListener("keydown", esc);
    };
  }, [menu]);

  return (
    <div ref={box} className="lg:hidden">
      <nav className="flex items-center gap-1 flex-shrink-0">
        <button
          type="button"
          onClick={() => {
            setCerca((v) => !v);
            setMenu(false);
          }}
          aria-expanded={cerca}
          aria-label={cerca ? "Chiudi la ricerca" : "Cerca nel catalogo"}
          className="btn btn-ghost text-sm w-10 h-10 p-0"
        >
          <span aria-hidden="true">{cerca ? "✕" : "🔎"}</span>
        </button>
        <CartNavLink variant="mobile" />
        <button
          type="button"
          onClick={() => {
            setMenu((v) => !v);
            setCerca(false);
          }}
          aria-expanded={menu}
          aria-haspopup="menu"
          aria-label="Menù"
          className="btn btn-ghost text-base w-10 h-10 p-0 relative"
        >
          <span aria-hidden="true">{menu ? "✕" : "☰"}</span>
          {/* I preferiti stanno nel menù: il pallino resta fuori, se no
              chiuderli lì dentro vorrebbe dire nasconderli. */}
          {!menu && hydrated && count > 0 && (
            <span className="absolute -top-1 -right-1 min-w-4 h-4 px-1 rounded-full bg-pink-ink text-white text-[9px] font-bold inline-flex items-center justify-center">
              {count}
            </span>
          )}
        </button>
      </nav>

      {cerca && (
        <div className="absolute left-0 right-0 top-full px-4 py-2 site-header-panel">
          <SearchBox autoFocus />
        </div>
      )}

      {menu && (
        <Pannello
          preferiti={hydrated ? count : 0}
          onAvvisami={() => {
            setMenu(false);
            setCampanella(true);
          }}
        />
      )}

      <AlertBell open={campanella} onOpenChange={setCampanella} />
    </div>
  );
}

function Pannello({ preferiti, onAvvisami }: { preferiti: number; onAvvisami: () => void }) {
  const router = useRouter();
  const { user, loading, logout } = useCustomer();
  const isAdmin = useIsAdmin();

  return (
    <div role="menu" className="absolute left-0 right-0 top-full site-header-panel px-2 py-2">
      {!loading && !user && <Voce href="/accedi">👤 Accedi</Voce>}
      {user && <Voce href="/profilo">👤 Il mio profilo</Voce>}
      {isAdmin && <Voce href="/admin">🔐 Pannello admin</Voce>}
      <Voce href="/preferiti">
        ♥ Preferiti
        {preferiti > 0 && (
          <span className="ml-auto inline-flex items-center justify-center min-w-5 h-5 px-1 rounded-full bg-pink-ink text-white text-[10px] font-bold">
            {preferiti}
          </span>
        )}
      </Voce>
      <button type="button" role="menuitem" onClick={onAvvisami} className={VOCE}>
        🔔 Avvisami dei nuovi arrivi
      </button>
      <div className="my-1.5 border-t border-ink/10" />
      <Voce href="/prezzi-carte-pokemon">📈 Prezzi carte Pokémon</Voce>
      <Voce href="/valuta-carte">🃏 Valuta le tue carte</Voce>
      <Voce href="/gift-card">🎁 Gift card</Voce>
      <Voce href="/recensioni">⭐ Recensioni</Voce>
      <Voce href="/contatti">✉️ Contatti</Voce>
      {user && (
        <>
          <div className="my-1.5 border-t border-ink/10" />
          <button
            type="button"
            role="menuitem"
            onClick={() => {
              logout();
              router.push("/");
            }}
            className={VOCE}
          >
            ↩ Esci
          </button>
        </>
      )}
    </div>
  );
}

const VOCE =
  "w-full flex items-center gap-2 px-3 py-2.5 rounded-xl text-sm text-left text-ink hover:bg-lilac-soft transition-colors";

function Voce({ href, children }: { href: string; children: React.ReactNode }) {
  return (
    <Link href={href} role="menuitem" className={VOCE}>
      {children}
    </Link>
  );
}
