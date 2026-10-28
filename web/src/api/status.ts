// Is the API reachable? The fetch wrapper reports every network error or 503 and every
// successful answer; the banner (components/ApiStatusBanner) listens.
type Listener = (reachable: boolean) => void;

let reachable = true;
const listeners = new Set<Listener>();

export function reportReachable(value: boolean): void {
  if (value === reachable) return;
  reachable = value;
  listeners.forEach((listener) => listener(value));
}

export function isReachable(): boolean {
  return reachable;
}

export function onReachableChange(listener: Listener): () => void {
  listeners.add(listener);
  return () => listeners.delete(listener);
}
