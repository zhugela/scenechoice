export interface NarrationSegment {
  kind: "text" | "dialogue";
  text: string;
  speakerName?: string;
}

export interface NarrationDialogueBeat {
  segments: NarrationSegment[];
  speaker: { id: string; name: string; role: string } | null;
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
  let expectedCloser: "”" | "」" | null = null;
  while (cursor < text.length) {
    const char = text[cursor];
    if (expectedCloser && char === expectedCloser) {
      expectedCloser = null;
    } else if (!expectedCloser && char === "“") {
      expectedCloser = "”";
    } else if (!expectedCloser && char === "「") {
      expectedCloser = "」";
    }

    let end = cursor + 1;
    const canBreak = !expectedCloser && end - start >= maxLength && /[。！？!?；;]/.test(char);
    if (canBreak) {
      const next = text[end];
      if (next === "”" || next === "」") end += 1;
      beats.push(text.slice(start, end));
      start = end;
      cursor = end;
      continue;
    }
    cursor = end;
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

export function identifyDialogueSpeaker(
  text: string,
  characters: { id: string; name: string; role: string }[],
): { id: string; name: string; role: string } | null {
  const match = text.match(/^\s*([^：:]{1,24})[：:]/);
  if (!match) return null;
  const name = match[1].trim();
  return characters.find((character) => character.name === name) ?? null;
}

export function splitNarrationDialogueBeats(
  text: string,
  characters: { id: string; name: string; role: string }[] = [],
): NarrationDialogueBeat[] {
  return splitNarrationBeats(text).map((segments) => {
    const fullText = segments.map((segment) => segment.text).join("");
    const speaker = identifyDialogueSpeaker(fullText, characters);
    return {
      speaker,
      segments: speaker
        ? segments.map((segment) => ({ ...segment, speakerName: speaker.name }))
        : segments,
    };
  });
}
