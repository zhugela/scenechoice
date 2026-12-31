import { defineStore } from "pinia";

import { api, ApiError } from "@/api";
import type {
  NarrationData,
  PlayOutcome,
  ReachedEnding,
  StoryBlueprint,
  StoryPresetSummary,
  StoryState,
  StorySummary,
} from "@/types";
import { syncStoryUrl } from "@/utils/shareLink";
import { streamNarration } from "@/utils/narrationStream";

export type GenerationStage = {
  key: string;
  label: string;
  state: "pending" | "active" | "done";
};

export type FailedAction =
  | { kind: "create" }
  | { kind: "open"; publicId: string }
  | { kind: "play"; publicId: string; choiceKey: string }
  | { kind: "narration"; publicId: string; sequence: number }
  | { kind: "action"; publicId: string; mode: "do" | "say" | "story" | "see"; text: string };

export type HomeFocus = "list" | "create";

const DEFAULT_STAGES: GenerationStage[] = [
  { key: "request", label: "发送灵感", state: "pending" },
  { key: "model", label: "模型生成蓝图（约 10–30 秒）", state: "pending" },
  { key: "validate", label: "校验结构 + 故事规则", state: "pending" },
  { key: "save", label: "保存存档", state: "pending" },
];

const STORY_HASH_PREFIX = "#story=";
const AUTOSAVE_STORY_KEY = "sc-autosave-story";
let viewSeq = 0;
let narrateSeq = 0;
let listLoadSeq = 0;

type ErrorState = { error: string | null; listLoadErrorOwner: number | null };

function setNonListError(store: ErrorState, message: string | null): void {
  store.listLoadErrorOwner = null;
  store.error = message;
}

export function readAutosaveStoryId(): string | null {
  if (typeof window === "undefined") return null;
  try {
    const value = window.localStorage.getItem(AUTOSAVE_STORY_KEY)?.trim();
    return value || null;
  } catch {
    return null;
  }
}

function freshStages(): GenerationStage[] {
  return DEFAULT_STAGES.map((stage) => ({ ...stage }));
}

function errorText(error: unknown): string {
  if (error instanceof ApiError) {
    if (error.status === 429 || error.code === 42901) return "操作太快了，请稍等几秒再试。";
    if (error.code === 50301) return "服务端暂未配置默认 DeepSeek 密钥，请填写自己的 Key 后重试。";
    return error.label;
  }
  return String(error);
}

function requiresUserApiKey(error: unknown): boolean {
  return error instanceof ApiError && error.code === 50301;
}

export function readStoryIdFromHash(): string | null {
  if (typeof window === "undefined") return null;
  const hash = window.location.hash;
  if (!hash.startsWith(STORY_HASH_PREFIX)) return null;
  const raw = hash.slice(STORY_HASH_PREFIX.length).trim();
  if (!raw) return null;
  try {
    return decodeURIComponent(raw);
  } catch {
    return null;
  }
}

export const useStoryStore = defineStore("story", {
  state: () => ({
    stories: [] as StorySummary[],
    loadingList: false,
    listLoadFailed: false,
    listLoadError: null as string | null,
    listLoadErrorOwner: null as number | null,
    presets: [] as StoryPresetSummary[],
    loadingPresets: false,
    presetLoadFailed: false,
    startingPresetId: null as string | null,
    errorNeedsApiKey: false,
    opening: false,
    /**
     * 当前打开的故事。blueprint 来自 /stories/{id}（不可变），state 来自 /state（可变进度）。
     * 两者分开存，避免把「规则算出来的数」和「模型写的故事」混成一个对象。
     */
    publicId: null as string | null,
    blueprint: null as StoryBlueprint | null,
    storyState: null as StoryState | null,
    narration: null as NarrationData | null,
    /** 生成故事时的分阶段状态：让用户看到「到哪一步了」，而不是干转圈。 */
    stages: freshStages(),
    creating: false,
    playing: false,
    narrating: false,
    streaming: false,
    streamingText: "",
    forking: false,
    narratedThroughSequence: 0,
    homeFocus: null as HomeFocus | null,
    draftInspiration: null as string | null,
    error: null as string | null,
    /** 上次「新建」用的输入：重试时不必让用户再打一遍。 */
    lastCreate: null as null | { inspiration: string; episodeCount: 3 | 5 },
    /** 上一次失败的动作，界面用它决定「重试」按钮重试什么。 */
    lastFailedAction: null as FailedAction | null,
  }),

  getters: {
    currentEpisode(state) {
      const storyState = state.storyState;
      const blueprint = state.blueprint;
      if (!storyState || !blueprint) return null;
      const ordered = [...storyState.episodes].sort((a, b) => a.number - b.number);
      const inProgress = ordered.find((episode) => episode.status === "in_progress");
      const planned = ordered.find((episode) => episode.status === "planned");
      const number =
        inProgress?.number ??
        planned?.number ??
        ordered[ordered.length - 1]?.number ??
        1;
      return blueprint.episodes.find((episode) => episode.number === number) ?? blueprint.episodes[0] ?? null;
    },
    reachedEnding(state): ReachedEnding | null {
      return state.storyState?.reached_ending ?? null;
    },
    finished(state): boolean {
      if (state.storyState?.reached_ending) return true;
      if (state.storyState?.status === "completed") return true;
      const episodes = state.storyState?.episodes ?? [];
      return episodes.length > 0 && episodes.every((episode) => episode.status === "completed");
    },
    needsNarration(state): boolean {
      if (state.narrating || state.playing) return false;
      const storyState = state.storyState;
      if (!storyState || storyState.status === "ready" || storyState.last_sequence <= 0) return false;
      if (!state.narration) return true;
      return (
        state.narration.sequence < storyState.last_sequence &&
        state.narratedThroughSequence < storyState.last_sequence
      );
    },
  },

  actions: {
    async loadStories() {
      const requestSeq = ++listLoadSeq;
      this.loadingList = true;
      this.listLoadFailed = false;
      const previousListError = this.listLoadError;
      const previousListErrorOwner = this.listLoadErrorOwner;
      try {
        const data = await api.listStories();
        if (requestSeq !== listLoadSeq) return;
        this.stories = data.items;
        if (
          previousListErrorOwner !== null &&
          this.listLoadErrorOwner === previousListErrorOwner &&
          this.error === previousListError
        ) this.error = null;
        this.listLoadError = null;
        this.listLoadErrorOwner = null;
      } catch (error) {
        if (requestSeq !== listLoadSeq) return;
        const message = errorText(error);
        this.listLoadFailed = true;
        this.listLoadError = message;
        const canClaimSharedError =
          this.error === null ||
          (previousListErrorOwner !== null &&
            this.listLoadErrorOwner === previousListErrorOwner &&
            this.error === previousListError);
        if (canClaimSharedError) {
          this.error = message;
          this.listLoadErrorOwner = requestSeq;
        } else {
          this.listLoadErrorOwner = null;
        }
      } finally {
        if (requestSeq === listLoadSeq) this.loadingList = false;
      }
    },

    async loadPresets() {
      this.loadingPresets = true;
      this.presetLoadFailed = false;
      try {
        this.presets = await api.listPresets();
      } catch {
        this.presets = [];
        this.presetLoadFailed = true;
      } finally {
        this.loadingPresets = false;
      }
    },

    async startPreset(presetId: string) {
      if (this.creating || this.opening || this.startingPresetId) return;
      const activeSeq = viewSeq;
      this.startingPresetId = presetId;
      setNonListError(this, null);
      this.errorNeedsApiKey = false;
      try {
        const created = await api.startPreset(presetId);
        if (activeSeq !== viewSeq) return;
        await this.openStory(created.public_id);
        if (this.publicId === created.public_id) void this.loadStories();
      } catch (error) {
        if (activeSeq !== viewSeq) return;
        this.errorNeedsApiKey = requiresUserApiKey(error);
        setNonListError(this, `剧目暂时无法开演：${errorText(error)}`);
      } finally {
        if (activeSeq === viewSeq && this.startingPresetId === presetId) {
          this.startingPresetId = null;
        }
      }
    },

    async createStory(inspiration: string, episodeCount: 3 | 5) {
      if (this.creating || this.opening || this.startingPresetId) return;
      const activeSeq = ++viewSeq;
      this.homeFocus = null;
      setNonListError(this, null);
      this.errorNeedsApiKey = false;
      this.creating = true;
      this.lastFailedAction = null;
      this.lastCreate = { inspiration, episodeCount };
      this.stages = freshStages();
      this.stages[0].state = "active";
      const tick = window.setTimeout(() => {
        if (activeSeq === viewSeq && this.stages[1]) this.stages[1].state = "active";
      }, 800);
      try {
        const created = await api.createStory(inspiration, episodeCount);
        if (activeSeq !== viewSeq) return;
        this.stages[0].state = "done";
        this.stages[1].state = "done";
        this.stages[2].state = "done";
        this.stages[3].state = "done";
        await this.openStory(created.public_id);
        await this.loadStories();
      } catch (error) {
        if (activeSeq !== viewSeq) return;
        this.stages.forEach((stage) => {
          if (stage.state === "active") stage.state = "pending";
        });
        this.lastFailedAction = { kind: "create" };
        this.errorNeedsApiKey = requiresUserApiKey(error);
        setNonListError(this, errorText(error));
      } finally {
        window.clearTimeout(tick);
        this.creating = false;
      }
    },

    /**
     * 同时拉取 detail + state，全部成功后才原子切换展示态。
     * 失败时保留原画面不变，避免残留上一份存档的过期旁白或半残状态。
     * 刷新/重开只读 /state.latest_narration 与 /state.reached_ending，绝不自动 POST 旁白。
     */
    async openStory(publicId: string) {
      const requestSeq = ++viewSeq;
      narrateSeq += 1;
      this.homeFocus = null;
      this.narratedThroughSequence = 0;
      setNonListError(this, null);
      this.errorNeedsApiKey = false;
      this.lastFailedAction = null;
      this.playing = false;
      this.narrating = false;
      this.forking = false;
      this.startingPresetId = null;
      this.opening = true;
      try {
        const [detail, state] = await Promise.all([
          api.storyDetail(publicId),
          api.storyState(publicId),
        ]);
        if (requestSeq !== viewSeq) return;
        this.publicId = publicId;
        this.blueprint = detail.blueprint;
        this.storyState = state;
        this.narration = state.latest_narration;
        this.playing = false;
        this.narrating = false;
        try {
          window.localStorage.setItem(AUTOSAVE_STORY_KEY, publicId);
        } catch {
          // 存储不可用时仍保留当前回合，菜单会温和提示无法继续。
        }
        syncStoryUrl(publicId);
      } catch (error) {
        if (requestSeq !== viewSeq) return;
        this.lastFailedAction = { kind: "open", publicId };
        this.errorNeedsApiKey = requiresUserApiKey(error);
        setNonListError(this, errorText(error));
      } finally {
        if (requestSeq === viewSeq) {
          this.opening = false;
        }
      }
    },

    async refreshState(expectedPublicId?: string, expectedViewSeq?: number): Promise<boolean> {
      const targetId = expectedPublicId ?? this.publicId;
      const activeSeq = expectedViewSeq ?? viewSeq;
      if (!targetId) return false;
      const state = await api.storyState(targetId);
      if (this.publicId !== targetId || activeSeq !== viewSeq) return false;
      this.storyState = state;
      this.narration = state.latest_narration;
      return true;
    },

    async play(choiceKey: string) {
      if (!this.publicId || this.playing) return;
      const targetId = this.publicId;
      const activeSeq = viewSeq;
      setNonListError(this, null);
      this.errorNeedsApiKey = false;
      this.playing = true;
      this.narratedThroughSequence = 0;
      this.lastFailedAction = null;
      let outcome: PlayOutcome;
      try {
        outcome = await api.play(targetId, choiceKey);
      } catch (error) {
        if (this.publicId === targetId && activeSeq === viewSeq) {
          this.lastFailedAction = { kind: "play", publicId: targetId, choiceKey };
          this.errorNeedsApiKey = requiresUserApiKey(error);
          setNonListError(this, errorText(error));
          this.playing = false;
        }
        return;
      }

      if (this.publicId !== targetId || activeSeq !== viewSeq) {
        return;
      }

      try {
        const synced = await this.refreshState(targetId, activeSeq);
        if (!synced) return;
      } catch (error) {
        if (this.publicId === targetId && activeSeq === viewSeq) {
          this.lastFailedAction = { kind: "open", publicId: targetId };
          this.errorNeedsApiKey = requiresUserApiKey(error);
          setNonListError(this, `进度已推进，但刷新状态失败：${errorText(error)}`);
        }
        return;
      } finally {
        if (this.publicId === targetId && activeSeq === viewSeq) {
          this.playing = false;
        }
      }

      if (this.publicId !== targetId || activeSeq !== viewSeq) {
        return;
      }

      void this.loadStories();
      await this.narrate(outcome.sequence, targetId, activeSeq);
    },

    async narrate(sequence: number, expectedPublicId?: string, expectedViewSeq?: number) {
      const targetId = expectedPublicId ?? this.publicId;
      const activeSeq = expectedViewSeq ?? viewSeq;
      if (!targetId || this.publicId !== targetId || activeSeq !== viewSeq) return;
      const activeNarrateSeq = ++narrateSeq;
      this.errorNeedsApiKey = false;
      this.narrating = true;
      this.streamingText = "";
      this.lastFailedAction = null;
      try {
        this.streaming = true;
        const data = await streamNarration(targetId, sequence, (delta) => { if (this.publicId === targetId && activeSeq === viewSeq) this.streamingText += delta; });
        if (
          this.publicId !== targetId ||
          activeSeq !== viewSeq ||
          activeNarrateSeq !== narrateSeq
        ) {
          return;
        }
        this.narration = data;
        this.narratedThroughSequence = Math.max(
          this.narratedThroughSequence,
          sequence,
          data.sequence,
        );
        if (this.storyState) {
          this.storyState = {
            ...this.storyState,
            latest_narration: data,
          };
        }
      } catch (error) {
        // 推进已经成功、只是旁白没写出来：提示可以重试，不要把整局游戏判死。
        if (
          this.publicId !== targetId ||
          activeSeq !== viewSeq ||
          activeNarrateSeq !== narrateSeq
        ) {
          return;
        }
        this.lastFailedAction = { kind: "narration", publicId: targetId, sequence };
        this.errorNeedsApiKey = requiresUserApiKey(error);
        setNonListError(this, `旁白没生成出来：${errorText(error)}`);
      } finally {
        this.streaming = false;
        this.streamingText = "";
        if (
          this.publicId === targetId &&
          activeSeq === viewSeq &&
          activeNarrateSeq === narrateSeq
        ) {
          this.narrating = false;
        }
      }
    },
    async submitAction(mode: "do" | "say" | "story" | "see", text: string): Promise<boolean> {
      if (!this.publicId || this.playing || this.narrating) return false;
      const target = this.publicId;
      const activeSeq = viewSeq;
      const actionText = text.trim();
      if (!actionText || actionText.length > 500) {
        this.errorNeedsApiKey = false;
        this.lastFailedAction = null;
        setNonListError(this, "自由行动需要填写 1–500 个字符。");
        return false;
      }
      setNonListError(this, null);
      this.errorNeedsApiKey = false;
      this.lastFailedAction = null;
      this.narrating = true;
      try {
        const data = await api.action(target, mode, actionText);
        if (this.publicId !== target || activeSeq !== viewSeq) return false;
        const synced = await this.refreshState(target, activeSeq);
        if (!synced || this.publicId !== target || activeSeq !== viewSeq) return false;
        this.narration = data;
        this.narratedThroughSequence = Math.max(this.narratedThroughSequence, data.sequence);
        return true;
      } catch (error) {
        if (this.publicId === target && activeSeq === viewSeq) {
          this.lastFailedAction = { kind: "action", publicId: target, mode, text: actionText };
          this.errorNeedsApiKey = requiresUserApiKey(error);
          setNonListError(this, errorText(error));
        }
        return false;
      } finally {
        if (this.publicId === target && activeSeq === viewSeq) this.narrating = false;
      }
    },

    async forkFromEpisode(fromEpisode: number) {
      if (!this.publicId || this.forking) return;
      const targetId = this.publicId;
      const activeSeq = viewSeq;
      this.forking = true;
      setNonListError(this, null);
      this.errorNeedsApiKey = false;
      try {
        const forked = await api.forkStory(targetId, fromEpisode);
        if (this.publicId !== targetId || activeSeq !== viewSeq) return;
        await this.openStory(forked.public_id);
        if (this.publicId === forked.public_id) {
          void this.loadStories();
        }
      } catch (error) {
        if (this.publicId !== targetId || activeSeq !== viewSeq) return;
        this.errorNeedsApiKey = requiresUserApiKey(error);
        if (error instanceof ApiError && error.status === 404 && error.code !== 40401) {
          setNonListError(this, "当前服务端尚未启用平行宇宙分叉接口，待后端上线后即可从指定集数重玩。");
        } else {
          setNonListError(this, `分叉重玩没有开启：${errorText(error)}`);
        }
      } finally {
        if (this.publicId === targetId && activeSeq === viewSeq) this.forking = false;
      }
    },

    async retryLastFailure() {
      const failed = this.lastFailedAction;
      if (!failed) return;
      if (failed.kind === "create" && this.lastCreate) {
        await this.createStory(this.lastCreate.inspiration, this.lastCreate.episodeCount);
      } else if (failed.kind === "open") {
        await this.openStory(failed.publicId);
      } else if (failed.kind === "play") {
        if (this.publicId !== failed.publicId) return;
        await this.play(failed.choiceKey);
      } else if (failed.kind === "narration") {
        if (this.publicId !== failed.publicId) return;
        await this.narrate(failed.sequence, failed.publicId, viewSeq);
      } else if (failed.kind === "action") {
        if (this.publicId !== failed.publicId) return;
        await this.submitAction(failed.mode, failed.text);
      }
    },

    backToList(focus: HomeFocus = "list", draft: string | null = null) {
      viewSeq += 1;
      narrateSeq += 1;
      this.homeFocus = focus;
      this.draftInspiration = draft;
      this.narratedThroughSequence = 0;
      this.opening = false;
      this.playing = false;
      this.narrating = false;
      this.streaming = false;
      this.streamingText = "";
      this.forking = false;
      this.errorNeedsApiKey = false;
      this.startingPresetId = null;
      this.publicId = null;
      this.blueprint = null;
      this.storyState = null;
      this.narration = null;
      setNonListError(this, null);
      this.lastFailedAction = null;
      syncStoryUrl(null);
      if (typeof window !== "undefined") {
        window.scrollTo({ top: 0 });
      }
    },
  },
});
