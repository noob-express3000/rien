import assert from "node:assert/strict";
import { beforeEach, test } from "node:test";

class Mem {
  m = new Map<string, string>();
  getItem(k: string) { return this.m.get(k) ?? null; }
  setItem(k: string, v: string) { this.m.set(k, v); }
  removeItem(k: string) { this.m.delete(k); }
}
const local = new Mem();
const session = new Mem();
Object.defineProperty(globalThis, "localStorage", { value: local, configurable: true });
Object.defineProperty(globalThis, "sessionStorage", { value: session, configurable: true });
const { stored } = await import("./storage.ts");
const saved = stored("rien.session");

beforeEach(() => { local.m.clear(); session.m.clear(); });

test("a saved chat is kept in localStorage and read back after the tab is gone", () => {
  saved.set({ id: "a", token: "t" });
  assert.equal(session.m.size, 0);
  assert.deepEqual(saved.get(), { id: "a", token: "t" });
});

test("a token left in sessionStorage by an older page is moved across", () => {
  session.setItem("rien.session", JSON.stringify({ id: "a", token: "t" }));
  assert.deepEqual(saved.get(), { id: "a", token: "t" });
  assert.equal(session.getItem("rien.session"), null);
  assert.ok(local.getItem("rien.session"));
});

test("clear removes it everywhere, and a damaged value reads as none", () => {
  saved.set({ id: "a", token: "t" });
  session.setItem("rien.session", "x");
  saved.clear();
  assert.equal(saved.get(), null);
  local.setItem("rien.session", "{not json");
  assert.equal(saved.get(), null);
});
