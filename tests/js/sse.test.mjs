import test from "node:test";
import assert from "node:assert/strict";
import { createSseParser } from "../../rowbot_next/static/sse.js";

test("parses events split across chunks", () => {
  const got = [];
  const feed = createSseParser((k, d) => got.push([k, d]));
  feed('event: text\ndata: {"text":"He');
  feed('llo"}\n\nevent: done\n');
  feed("data: {}\n\n");
  assert.deepEqual(got, [["text", { text: "Hello" }], ["done", {}]]);
});

test("ignores comments and keeps multi-line data", () => {
  const got = [];
  const feed = createSseParser((k, d) => got.push([k, d]));
  feed(': ping\n\nevent: message\ndata: {"a":\ndata: 1}\n\n');
  assert.deepEqual(got, [["message", { a: 1 }]]);
});
