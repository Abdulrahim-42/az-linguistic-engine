function normalize(text) {
  if (!text) return "";
  let t = text.replace(/\s+/g, " ").trim();
  t = t.replace(/[“”]/g, '"').replace(/[‘’]/g, "'");
  t = t.replace(/—/g, "-");
  t = t.replace(/\s*-\s*/g, "-");
  t = t.replace(/\s*,\s*/g, ", ");
  t = t.replace(/\s*\.\s*/g, ". ");
  t = t.replace(/\s*!+\s*/g, "! ");
  t = t.replace(/\s*\?+\s*/g, "? ");
  t = t.replace(/\s+$/, "");
  return t;
}

module.exports = { normalize };
