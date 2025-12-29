export type Role = "client" | "gerant";

export type AuthUser = {
  id: number;
  email: string;
  fullName: string;
  company: string;
  role: Role;
  sessionId: string;
};

type StoredAuth = {
  user: AuthUser;
};

const KEY = "sw_auth";
const DRIVER_KEY = "sw_driver_name";

export function getAuth(): AuthUser | null {
  if (typeof window === "undefined") return null;
  try {
    const raw = window.localStorage.getItem(KEY);
    if (!raw) return null;
    const parsed = JSON.parse(raw) as StoredAuth;
    return parsed?.user || null;
  } catch {
    return null;
  }
}

export function setAuth(user: AuthUser) {
  window.localStorage.setItem(KEY, JSON.stringify({ user } satisfies StoredAuth));
  if (user.fullName) {
    window.localStorage.setItem(DRIVER_KEY, user.fullName);
  }
}

export function clearAuth() {
  window.localStorage.removeItem(KEY);
  window.localStorage.removeItem(DRIVER_KEY);
}
