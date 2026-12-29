export interface NarrationSegment {
  kind: "text" | "dialogue";
  text: string;
}

const QUOTE_PAIRS: Record<string, string> = {
  "“": "”",
  "「": "」",
};

export function splitNarrationSegments(text: string): NarrationSegment[] {
  if (!text) return [];

  const segments: NarrationSegment[] = [];
  let cursor = 0;
  while (cursor < text.length) {
    let openerIndex = -1;
    let opener = "";
    for (const candidate of Object.keys(QUOTE_PAIRS)) {
      const index = text.indexOf(candidate, cursor);
      if (index !== -1 && (openerIndex === -1 || index < openerIndex)) {
        openerIndex = index;
        opener = candidate;
      }
    }

    if (openerIndex === -1) {
      segments.push({ kind: "text", text: text.slice(cursor) });
      break;
    }

    const closerIndex = text.indexOf(QUOTE_PAIRS[opener], openerIndex + opener.length);
    if (closerIndex === -1) {
      segments.push({ kind: "text", text: text.slice(cursor) });
      break;
    }

    if (openerIndex > cursor) {
      segments.push({ kind: "text", text: text.slice(cursor, openerIndex) });
    }
    const end = closerIndex + QUOTE_PAIRS[opener].length;
    segments.push({ kind: "dialogue", text: text.slice(openerIndex, end) });
    cursor = end;
  }

  return segments;
}
