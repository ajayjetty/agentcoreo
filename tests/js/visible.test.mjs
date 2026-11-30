import test from "node:test";
import assert from "node:assert/strict";

test("hidden characters show on an approval card", async () => {
  const { visible } = await import("../../agentcoreo/static/visible.js");
  assert.equal(visible("rm ‮txt.exe"), "rm \\u{202e}txt.exe");
  assert.equal(visible("a​b\rc\u001b[2K"), "a\\u{200b}b\\u{d}c\\u{1b}[2K");
  assert.equal(visible("two\nlines\tcafé \u{1F600}"), "two\nlines\tcafé \u{1F600}");
});

test("blank-looking letters and fake line breaks show", async () => {
  const { visible, oneLine } = await import("../../agentcoreo/static/visible.js");
  assert.equal(visible("a\u3164b\u00a0c\u2800d\u034fe"), "a\\u{3164}b\\u{a0}c\\u{2800}d\\u{34f}e");
  assert.equal(oneLine("safe.txt\n\nhello"), "safe.txt\\u{a}\\u{a}hello");
});
