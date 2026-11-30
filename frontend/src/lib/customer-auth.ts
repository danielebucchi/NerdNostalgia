"use client";

import { useCallback, useEffect, useState } from "react";
import { PUBLIC_API_BASE } from "@/lib/api";
import { clearToken, setStoredUser, setToken, type AdminUser } from "@/lib/auth-store";
import { CONSENSI } from "@/lib/legal";

/* Sessione del CLIENTE, tenuta separata da quella dell'admin.
 *
 * Chiavi diverse apposta: se condividessero lo storage, entrare nel pannello
 * admin ti farebbe comparire anche come cliente sul sito pubblico (e
 * viceversa), con due identita' sovrapposte e nessun modo di uscire da una
 * sola delle due. */
const TOKEN_KEY = "nn:customer-token";
const USER_KEY = "nn:customer-user";
const EVENT = "nn:customer-auth-change";

export interface CustomerUser {
  id: number;
  username: string;
  email: string;
  full_name: string | null;
  role: string;
}

export function getCustomerToken(): string | null {
  if (typeof window === "undefined") return null;
  return window.localStorage.getItem(TOKEN_KEY);
}

export function setCustomerSession(token: string, user: CustomerUser): void {
  window.localStorage.setItem(TOKEN_KEY, token);
  window.localStorage.setItem(USER_KEY, JSON.stringify(user));
  window.dispatchEvent(new Event(EVENT));
}

export function clearCustomerSession(): void {
  // Chi era entrato da /accedi come admin esce anche dagli strumenti admin:
  // "Esci" deve lasciare il sito come lo vede un visitatore qualsiasi.
  if (readUser()?.role === "ADMIN") clearToken();
  window.localStorage.removeItem(TOKEN_KEY);
  window.localStorage.removeItem(USER_KEY);
  window.dispatchEvent(new Event(EVENT));
}

function readUser(): CustomerUser | null {
  if (typeof window === "undefined") return null;
  const raw = window.localStorage.getItem(USER_KEY);
  if (!raw) return null;
  try {
    return JSON.parse(raw) as CustomerUser;
  } catch {
    return null;
  }
}

/** Sessione corrente. `loading` evita di mostrare "Accedi" per un istante
 *  a chi è già dentro, allo stesso modo del carrello. */
export function useCustomer(): {
  user: CustomerUser | null;
  loading: boolean;
  logout: () => void;
} {
  const [user, setUser] = useState<CustomerUser | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    setUser(readUser());
    setLoading(false);
    function onChange() {
      setUser(readUser());
    }
    window.addEventListener(EVENT, onChange);
    window.addEventListener("storage", onChange);
    return () => {
      window.removeEventListener(EVENT, onChange);
      window.removeEventListener("storage", onChange);
    };
  }, []);

  const logout = useCallback(() => clearCustomerSession(), []);
  return { user, loading, logout };
}

async function parseError(res: Response): Promise<string> {
  try {
    const body = await res.json();
    if (body?.detail) {
      return typeof body.detail === "string"
        ? body.detail
        : "Controlla i dati inseriti.";
    }
  } catch {
    /* corpo non JSON */
  }
  return `Errore ${res.status}`;
}

async function loadProfile(token: string): Promise<CustomerUser> {
  const res = await fetch(`${PUBLIC_API_BASE}/api/auth/me`, {
    headers: { Authorization: `Bearer ${token}` },
    cache: "no-store",
  });
  if (!res.ok) throw new Error(await parseError(res));
  return (await res.json()) as CustomerUser;
}

export async function registerCustomer(input: {
  email: string;
  password: string;
  full_name?: string;
  marketing_consent: boolean;
  /** Almeno 14 anni: senza, il server rifiuta la registrazione. */
  age_confirmed: boolean;
  consent_text?: string;
  consent_version?: string;
}): Promise<CustomerUser> {
  const res = await fetch(`${PUBLIC_API_BASE}/api/auth/register`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(input),
  });
  if (!res.ok) throw new Error(await parseError(res));
  const { access_token } = await res.json();
  const user = await loadProfile(access_token);
  setCustomerSession(access_token, user);
  return user;
}

export async function loginCustomer(
  email: string,
  password: string,
): Promise<CustomerUser> {
  // Il login usa il form OAuth2: per i clienti username = email, l'admin
  // entra con il suo username.
  const body = new URLSearchParams({ username: email, password });
  const res = await fetch(`${PUBLIC_API_BASE}/api/auth/login`, {
    method: "POST",
    body,
  });
  if (!res.ok) {
    throw new Error(
      res.status === 401
        ? "Email o password non corretti."
        : await parseError(res),
    );
  }
  const { access_token } = await res.json();
  const user = await loadProfile(access_token);
  // L'admin sul sito pubblico: stesso token anche come sessione admin, cosi'
  // le pagine articolo gli mostrano "Modifica" senza passare dal pannello.
  if (user.role === "ADMIN") {
    setToken(access_token);
    setStoredUser(user as AdminUser);
  }
  setCustomerSession(access_token, user);
  return user;
}

/** Chiamata autenticata come cliente. Se il token è scaduto pulisce la
 *  sessione, così l'interfaccia non resta a mostrare dati di nessuno. */
export async function customerFetch<T>(
  path: string,
  init?: { method?: string; body?: unknown },
): Promise<T> {
  const token = getCustomerToken();
  if (!token) throw new Error("Non autenticato");
  const res = await fetch(`${PUBLIC_API_BASE}${path}`, {
    method: init?.method ?? "GET",
    headers: {
      Authorization: `Bearer ${token}`,
      ...(init?.body === undefined
        ? {}
        : { "Content-Type": "application/json" }),
    },
    body: init?.body === undefined ? undefined : JSON.stringify(init.body),
    cache: "no-store",
  });
  if (res.status === 401) {
    clearCustomerSession();
    throw new Error("Sessione scaduta, accedi di nuovo.");
  }
  if (!res.ok) throw new Error(await parseError(res));
  // 204: il DELETE della rubrica non restituisce un corpo da leggere.
  if (res.status === 204) return undefined as T;
  return (await res.json()) as T;
}

export interface ConsentState {
  email: string;
  marketing_consent: boolean;
}

/** Consenso promozionale dal link nelle email: il token basta, niente login.
 *  Chi vuole smettere di ricevere le email non deve prima ricordarsi la
 *  password — e lo stesso link serve ad annullare un clic per sbaglio. */
export async function setConsentByToken(
  token: string,
  marketing_consent: boolean,
): Promise<ConsentState> {
  const res = await fetch(`${PUBLIC_API_BASE}/api/auth/unsubscribe`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ token, marketing_consent }),
  });
  if (!res.ok) throw new Error(await parseError(res));
  return (await res.json()) as ConsentState;
}

/** La stessa spunta, per chi è già dentro: è quella che l'email di
 *  benvenuto promette di trovare nel profilo. */
export async function getMarketingConsent(): Promise<ConsentState> {
  return customerFetch<ConsentState>("/api/auth/me/marketing-consent");
}

export async function setMarketingConsent(
  marketing_consent: boolean,
): Promise<ConsentState> {
  const token = getCustomerToken();
  if (!token) throw new Error("Non autenticato");
  const res = await fetch(
    `${PUBLIC_API_BASE}/api/auth/me/marketing-consent`,
    {
      method: "PUT",
      headers: {
        "Content-Type": "application/json",
        Authorization: `Bearer ${token}`,
      },
      body: JSON.stringify({
        marketing_consent,
        ...(marketing_consent
          ? { consent_text: CONSENSI.marketing.testo, consent_version: CONSENSI.marketing.versione }
          : {}),
      }),
    },
  );
  if (res.status === 401) {
    clearCustomerSession();
    throw new Error("Sessione scaduta, accedi di nuovo.");
  }
  if (!res.ok) throw new Error(await parseError(res));
  return (await res.json()) as ConsentState;
}

/** Chiede il link per reimpostare la password.
 *
 *  Il server risponde allo stesso modo che l'account esista o no: non
 *  c'è niente da distinguere qui, e non deve esserci. */
export async function requestPasswordReset(email: string): Promise<string> {
  const res = await fetch(`${PUBLIC_API_BASE}/api/auth/forgot-password`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ email }),
  });
  if (!res.ok) throw new Error(await parseError(res));
  return (await res.json()).detail as string;
}

export async function resetPassword(
  token: string,
  password: string,
): Promise<string> {
  const res = await fetch(`${PUBLIC_API_BASE}/api/auth/reset-password`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ token, password }),
  });
  if (!res.ok) throw new Error(await parseError(res));
  return (await res.json()).detail as string;
}

/** Cancella il profilo. La password serve al server come prova che a
 *  chiederlo sia il titolare, non chi gli ha trovato il telefono
 *  sbloccato. */
export async function deleteAccount(password: string): Promise<string> {
  const token = getCustomerToken();
  if (!token) throw new Error("Non autenticato");
  const res = await fetch(`${PUBLIC_API_BASE}/api/auth/me`, {
    method: "DELETE",
    headers: {
      Authorization: `Bearer ${token}`,
      "Content-Type": "application/json",
    },
    body: JSON.stringify({ password }),
  });
  if (!res.ok) throw new Error(await parseError(res));
  clearCustomerSession();
  return (await res.json()).detail as string;
}
