// Characters that draw nothing, look like a space or reorder text are written out, so an approval card shows exactly what will run.
const code = (c) => "\\u{" + c.codePointAt(0).toString(16) + "}";
export function visible(text) {
  return String(text).replace(/[\p{Cc}\p{Cf}\p{Zl}\p{Zp}\p{Zs}\p{Default_Ignorable_Code_Point}\u2800]/gu, (c) =>
    c === "\n" || c === "\t" || c === " " ? c : code(c));
}
// For names and links: a line break here could pass for the next field.
export function oneLine(text) {
  return visible(text).replace(/[\n\t]/g, code);
}
