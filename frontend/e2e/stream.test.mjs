// Real messages recorded from Yahoo's stream while the NSE was open on 30 Dec 2026, with yfinance's reading of each.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import { TickFilter, decode, stateOf } from "../src/yahoo.ts";

const near = (a, b) => assert.ok(Math.abs(a - b) <= Math.abs(b) * 1e-6 + 1e-9, `${a} is not ${b}`);
test("reads real NSE messages exactly as yfinance does", () => {
  const all = JSON.parse(readFileSync(new URL("./ticks.json", import.meta.url)));
  assert.ok(all.length >= 15);
  for (const m of all) {
    const t = decode(m.raw);
    assert.equal(t.symbol, m.id); assert.equal(t.time, m.time); near(t.price, m.price); near(t.change ?? 0, m.change);
    near(t.volume ?? 0, m.vol); near(t.day_high ?? 0, m.high); near(t.day_low ?? 0, m.low); near(t.open ?? 0, m.open); near(t.previous_close ?? 0, m.prev);
  }
});
test("refuses damaged messages", () => { assert.equal(decode(""), null); assert.equal(decode(btoa("\x0a\x20abc")), null); });
test("filters ticks like the server", () => {
  const f = new TickFilter(), t = (price, time) => ({ symbol: "A", price, time }), old = { price: 100, time: 1000 };
  assert.ok(f.accept(t(101, 1001), old, 2000));
  assert.ok(!f.accept(t(101, 999), old, 2000));
  assert.ok(!f.accept(t(101, 100000), old, 2000));
  assert.ok(!f.accept(t(130, 1002), old, 2000), "a lone jump waits");
  assert.ok(f.accept(t(130.5, 1003), old, 2000), "a second tick confirms it");
  assert.deepEqual(f.rejected, { out_of_order: 1, future_timestamp: 1, unconfirmed_jump: 1 });
});
test("drops an index's yesterday's close when it appears as a new price", () => {
  // Sensex, 30 Dec 2026: 81633.41, then 82181.98 (the previous close), then 81633.41 again
  const f = new TickFilter(), t = (price, time) => ({ symbol: "^BSESN", price, time }), old = { price: 81633.41, time: 1000, prev: 82181.98 };
  assert.ok(!f.accept(t(82181.98, 1001), old, 2000));
  assert.ok(f.accept(t(81633.41, 1002), old, 2000));
  assert.ok(!f.accept(t(82181.98, 1003), old, 2000));
  assert.ok(!f.accept(t(82181.98, 1004), old, 2000));
  assert.ok(f.accept({ symbol: "ITC.NS", price: 300, time: 1001 }, { price: 301, time: 1000, prev: 300 }, 2000), "a share can return there");
});
test("names the state of a price", () => { assert.equal(stateOf(false, 1), "CLOSED"); assert.equal(stateOf(true, 5), "LIVE"); assert.equal(stateOf(true, 300), "DELAYED"); assert.equal(stateOf(true, 5000), "STALE"); });
