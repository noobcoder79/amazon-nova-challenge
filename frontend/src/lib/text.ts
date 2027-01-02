// The same helpers as backend/app/services/text.py. shared/golden.json keeps the two in step.

// Python and JavaScript disagree about a few whitespace characters, so both sides name them.
export const SPACE = "[\\s\\u0085\\ufeff\\x1c-\\x1f]+";
const SPACE_RE = new RegExp(SPACE, "g");
const SENTENCE_END = [".", "!", "?", "\u2026", "\u0964"];

/** Python counts characters, JavaScript counts UTF-16 units. An emoji would make the results differ. */
export const chars = (text: string): string[] => Array.from(text);

export function collapse(text: string): string {
  return text.replace(SPACE_RE, " ").replace(/^ +| +$/g, "");
}

export function shorten(text: string, limit: number): string {
  const clean = chars(collapse(text));
  if (clean.length <= limit) return clean.join("");
  let head = clean.slice(0, limit - 1);
  const space = head.lastIndexOf(" ");
  if (space > Math.floor(limit / 2)) head = head.slice(0, space);
  return head.join("").replace(/ +$/, "") + "\u2026";
}

export function asSentence(text: string): string {
  const clean = collapse(text);
  return !clean || SENTENCE_END.some((end) => clean.endsWith(end)) ? clean : `${clean}.`;
}
