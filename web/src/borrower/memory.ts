// What the borrower portal remembers for the session (never stored on the server). Guarded: storage may be unavailable.
export function remember(key: string, value: string): void {
  try { sessionStorage.setItem(key, value); } catch { /* storage unavailable: the page still works */ }
}
export function recall(key: string): string | null {
  try { return sessionStorage.getItem(key); } catch { return null; }
}
