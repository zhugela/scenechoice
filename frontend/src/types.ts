export interface ApiEnvelope<T> {
  code: number;
  message: string;
  data: T;
}

export interface MetricBlueprint {
  id: string;
  name: string;
  description: string;
  initial_value: number;
  low_label: string;
  high_label: string;
}

export interface ChoiceBlueprint {
  id: string;
  text: string;
  intent: string;
  effects: { metric_id: string; delta: number }[];
  consequence_hint: string;
}

export interface EpisodeBlueprint {
  number: number;
  objective: string;
  conflict: string;
  character_ids: string[];
  required_events: string[];
  cliffhanger: string | null;
  resolution: string | null;
  choices: ChoiceBlueprint[];
}

export interface EndingBlueprint {
  id: string;
  title: string;
  summary: string;
  category: "low" | "high" | "mixed";
  conditions: { metric_id: string; operator: string; value: number }[];
  priority: number;
}

export interface StoryBlueprint {
  title: string;
  logline: string;
  genre: string;
  theme: string;
  episode_count: 3 | 5;
  metrics: MetricBlueprint[];
  episodes: EpisodeBlueprint[];
  endings: EndingBlueprint[];
}

export interface StorySummary {
  public_id: string;
  title: string;
  logline: string;
  genre: string;
  theme: string;
  episode_count: number;
  status: string;
}

export interface StoryDetail {
  public_id: string;
  blueprint: StoryBlueprint;
}

export interface MetricState {
  metric_id: string;
  current_value: number;
}

export interface EpisodeState {
  number: number;
  status: "planned" | "in_progress" | "completed";
}

export interface NarrationData {
  public_id?: string;
  sequence: number;
  text: string;
  model: string;
}

export interface ReachedEnding {
  ending_key: string;
  title: string;
  summary: string;
  category: string;
}

export interface UnlockedCharacterCard {
  id: string;
  name: string;
  role: string;
  goal: string;
  hidden_truth: string;
}

export interface StoryState {
  public_id: string;
  status: string;
  metrics: MetricState[];
  episodes: EpisodeState[];
  last_sequence: number;
  latest_narration: NarrationData | null;
  reached_ending: ReachedEnding | null;
  unlocked_character_cards?: UnlockedCharacterCard[] | null;
}

export interface PlayOutcome {
  public_id: string;
  status: string;
  episode_number: number;
  next_episode_number: number | null;
  metrics: MetricState[];
  ending_key: string | null;
  sequence: number;
}
