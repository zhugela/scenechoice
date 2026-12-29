import type { StoryBlueprint, StoryStateChange } from "@/types";

export interface ChronicleMetricDelta {
  metricId: string;
  name: string;
  delta: number;
  label: string;
}

export interface ChronicleEntry {
  sequence: number;
  episodeNumber: number | null;
  choiceText: string;
  metricDeltas: ChronicleMetricDelta[];
}

export interface ChoiceEcho {
  sequence: number;
  episodeNumber: number | null;
  choiceText: string;
}

function numberFrom(value: unknown): number | null {
  return typeof value === "number" && Number.isFinite(value) ? value : null;
}

function choiceLookup(blueprint: StoryBlueprint | null): Map<string, { episode: number; text: string }> {
  const result = new Map<string, { episode: number; text: string }>();
  for (const episode of blueprint?.episodes ?? []) {
    for (const choice of episode.choices ?? []) {
      result.set(choice.id, { episode: episode.number, text: choice.text });
    }
  }
  return result;
}

function choiceText(change: StoryStateChange, lookup: Map<string, { episode: number; text: string }>): string {
  const text = change.after_state?.text;
  if (typeof text === "string" && text.trim()) return text;
  return lookup.get(change.entity_key)?.text ?? "已做选择";
}

function episodeNumber(change: StoryStateChange, lookup: Map<string, { episode: number; text: string }>): number | null {
  const episode = numberFrom(change.after_state?.episode);
  return episode ?? lookup.get(change.entity_key)?.episode ?? null;
}

export function buildChronicle(
  changes: StoryStateChange[] | undefined,
  blueprint: StoryBlueprint | null,
): ChronicleEntry[] {
  const sorted = [...(changes ?? [])].sort((a, b) => a.sequence - b.sequence);
  const lookup = choiceLookup(blueprint);
  const entries: ChronicleEntry[] = [];
  let current: ChronicleEntry | null = null;

  for (const change of sorted) {
    if (change.event_type === "choice_selected") {
      current = {
        sequence: change.sequence,
        episodeNumber: episodeNumber(change, lookup),
        choiceText: choiceText(change, lookup),
        metricDeltas: [],
      };
      entries.push(current);
      continue;
    }
    if (change.event_type !== "metric_changed" || !current) continue;
    const after = numberFrom(change.after_state?.delta);
    const beforeValue = numberFrom(change.before_state?.current_value);
    const afterValue = numberFrom(change.after_state?.current_value);
    const delta = after ?? (beforeValue !== null && afterValue !== null ? afterValue - beforeValue : null);
    if (delta === null) continue;
    const metricName = blueprint?.metrics.find((metric) => metric.id === change.entity_key)?.name ?? change.entity_key;
    current.metricDeltas.push({
      metricId: change.entity_key,
      name: metricName,
      delta,
      label: delta > 0 ? `+${delta}` : `${delta}`,
    });
  }
  return entries;
}

export function latestChoiceEcho(
  changes: StoryStateChange[] | undefined,
  blueprint: StoryBlueprint | null,
): ChoiceEcho | null {
  const entries = buildChronicle(changes, blueprint);
  const latest = entries[entries.length - 1];
  return latest ? {
    sequence: latest.sequence,
    episodeNumber: latest.episodeNumber,
    choiceText: latest.choiceText,
  } : null;
}
