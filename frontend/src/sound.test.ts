import assert from "node:assert/strict";
import { test } from "node:test";
import { createLoader, looksLikeAudio, soundUrl } from "./soundfiles.ts";

const bytes = (...b: number[]) => new Uint8Array(b).buffer;
const OGG = bytes(0x4f, 0x67, 0x67, 0x53, 0, 0);
const html = () => new TextEncoder().encode("<!doctype html><html></html>").buffer as ArrayBuffer;

test("paths are same-origin, Opus where it plays and MP3 otherwise", () => {
  assert.equal(soundUrl("fx-tick", true), "/sound/fx-tick.ogg");
  assert.equal(soundUrl("bed-chat", false), "/sound/bed-chat.mp3");
});

test("only Ogg and MP3 bytes count as audio, not the HTML a server answers for a missing file", () => {
  assert.ok(looksLikeAudio(OGG));
  assert.ok(looksLikeAudio(bytes(0x49, 0x44, 0x33, 4)));
  assert.ok(looksLikeAudio(bytes(0xff, 0xfb, 0x90, 0)));
  assert.ok(!looksLikeAudio(html()));
  assert.ok(!looksLikeAudio(new ArrayBuffer(0)));
});

test("a file is fetched once, then served from memory", async () => {
  let fetched = 0;
  const l = createLoader(async () => { fetched++; return OGG; }, async () => "buffer", true);
  assert.equal(l.get("fx-tick"), undefined, "not ready on the first ask: the caller plays its synth");
  assert.equal(await l.load("fx-tick"), "buffer");
  assert.equal(l.get("fx-tick"), "buffer");
  await l.load("fx-tick");
  assert.equal(fetched, 1);
});

test("a missing file, an HTML answer or a decode error ends as null, once, without throwing", async () => {
  let fetched = 0;
  const l = createLoader(async (url) => {
    fetched++;
    if (url.includes("gone")) throw new Error("404");
    return url.includes("html") ? html() : OGG;
  }, async () => { throw new Error("bad data"); }, true);
  for (const name of ["gone", "html", "broken"]) {
    assert.equal(await l.load(name), null);
    assert.ok(l.failed(name));
    assert.equal(l.get(name), undefined);
    await l.load(name);
  }
  assert.equal(fetched, 3, "no retries");
});

test("the reveal says the background sound deepened only when it was heard", async () => {
  const { deepDisclosure, DEEP_DISCLOSURE } = await import("./soundfiles.ts");
  assert.equal(deepDisclosure(true), DEEP_DISCLOSURE);
  assert.match(DEEP_DISCLOSURE, /lower and closer/);
  assert.equal(deepDisclosure(false), null);
});
