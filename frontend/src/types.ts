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

export interface CharacterPublicBlueprint {
  id: string;
  name: string;
  role: string;
  goal: string;
  personality: string[];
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
  characters?: CharacterPublicBlueprint[];
}

export interface StorySummary {
  public_id: string;
  title: string;
  logline: string;
  genre: string;
  theme: string;
  episode_count: number;
  status: string;
  /** Present in the API contract, while older or hand-written fixtures may omit it. */
  updated_at?: string | null;
}

export interface StoryPresetSummary {
  id: string;
  title: string;
  genre: string;
  theme: string;
  logline: string;
  episode_count: number;
  tagline: string;
  mood?: string;
  accent_color?: string;
}

export type CollectedClue = {
  id?: string;
  title?: string;
  name?: string;
  text?: string;
  description?: string;
  episode_number?: number;
} | string;

export interface ClueProgress {
  collected: number;
  total: number;
}

export interface PathStep {
  episode_number: number;
  choice_id: string;
  choice_text: string;
}

export interface DeadEndSample {
  sample_path: PathStep[];
  final_metrics: Record<string, number>;
}

export interface ReachableEndingSummary {
  ending_id: string;
  hit_count: number;
  hit_rate: number;
  sample_path: PathStep[];
  final_metrics: Record<string, number>;
}

export interface MetricCoverageSummary {
  min_reached: number;
  max_reached: number;
  span: number;
}

export interface CheckStoryPlanData {
  is_structurally_valid: boolean;
  is_playable_complete: boolean;
  validator_issues: string[];
  total_paths: number;
  dead_end_count: number;
  dead_end_samples: DeadEndSample[];
  reachable_endings: ReachableEndingSummary[];
  unreachable_ending_ids: string[];
  metric_coverage: Record<string, MetricCoverageSummary>;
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
  recent_state_changes?: StoryStateChange[];
  collected_clues?: CollectedClue[] | null;
  clue_progress?: ClueProgress | null;
}

export interface StoryStateChange {
  sequence: number;
  entity_type: string;
  entity_key: string;
  event_type: string;
  before_state: Record<string, unknown> | null;
  after_state: Record<string, unknown> | null;
  source: string;
  occurred_at: string;
}

export interface ForkStoryOutcome {
  public_id: string;
  source_public_id: string;
  from_episode: number;
  replayed_choices: number;
  copied_narrations: number;
  status: string;
  title: string;
  episode_count: number;
  metrics: MetricState[];
  episodes: EpisodeState[];
  last_sequence: number;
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
