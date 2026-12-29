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

function splitLongBeat(text: string, maxLength = 120): string[] {
  if (text.length <= maxLength) return [text];
  const beats: string[] = [];
  let start = 0;
  let cursor = 0;
  while (cursor < text.length) {
    cursor += 1;
    const shouldBreak = cursor - start >= maxLength && /[。！？!?；;]/.test(text[cursor - 1] ?? "");
    if (shouldBreak || cursor === text.length) {
      beats.push(text.slice(start, cursor));
      start = cursor;
    }
  }
  if (start < text.length) beats.push(text.slice(start));
  return beats;
}

export function splitNarrationBeats(text: string): NarrationSegment[][] {
  if (!text) return [];
  const beats: NarrationSegment[][] = [];
  let buffer = "";
  const flush = () => {
    if (!buffer) return;
    for (const part of splitLongBeat(buffer)) beats.push(splitNarrationSegments(part));
    buffer = "";
  };
  for (const token of text.split(/(\r?\n+)/)) {
    if (/^\r?\n+$/.test(token)) {
      buffer += token;
      flush();
    } else {
      buffer += token;
    }
  }
  flush();
  return beats;
}
