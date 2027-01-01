import '@testing-library/jest-dom/vitest'

// Node 26 exposes an experimental global localStorage that jsdom removes; provide a simple
// in-memory storage for tests so browser storage code behaves deterministically.
const store = new Map<string, string>()
const memoryStorage = {
  getItem: (k: string) => store.get(k) ?? null,
  setItem: (k: string, v: string) => { store.set(k, String(v)) },
  removeItem: (k: string) => { store.delete(k) },
  clear: () => { store.clear() },
  key: (i: number) => Array.from(store.keys())[i] ?? null,
  get length() { return store.size },
}
Object.defineProperty(globalThis, 'localStorage', { value: memoryStorage, configurable: true, writable: true })
