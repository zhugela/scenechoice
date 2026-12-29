export const STORAGE_KEY = "sc-deepseek-api-key";

function getStorage(kind: "sessionStorage" | "localStorage"): Storage | null {
  try {
    if (typeof window === "undefined") return null;
    return window[kind];
  } catch {
    return null;
  }
}

export function readStoredApiKey(): { apiKey: string; persist: boolean } {
  let session = "";
  try { session = getStorage("sessionStorage")?.getItem(STORAGE_KEY)?.trim() ?? ""; } catch { /* ignore */ }
  if (session) return { apiKey: session, persist: false };
  let local = "";
  try { local = getStorage("localStorage")?.getItem(STORAGE_KEY)?.trim() ?? ""; } catch { /* ignore */ }
  if (local) return { apiKey: local, persist: true };
  return { apiKey: "", persist: false };
}

export function getActiveApiKey(): string {
  return readStoredApiKey().apiKey.trim();
}

export function clearStoredApiKey(): void {
  try { getStorage("sessionStorage")?.removeItem(STORAGE_KEY); } catch { /* ignore */ }
  try { getStorage("localStorage")?.removeItem(STORAGE_KEY); } catch { /* ignore */ }
}

export function saveStoredApiKey(rawKey: string, persist: boolean): { apiKey: string; persist: boolean } {
  const apiKey = rawKey.trim();
  if (!apiKey) {
    clearStoredApiKey();
    return { apiKey: "", persist: false };
  }
  if (persist) {
    try { getStorage("localStorage")?.setItem(STORAGE_KEY, apiKey); } catch { /* ignore */ }
    try { getStorage("sessionStorage")?.removeItem(STORAGE_KEY); } catch { /* ignore */ }
  } else {
    try { getStorage("sessionStorage")?.setItem(STORAGE_KEY, apiKey); } catch { /* ignore */ }
    try { getStorage("localStorage")?.removeItem(STORAGE_KEY); } catch { /* ignore */ }
  }
  return { apiKey, persist };
}
