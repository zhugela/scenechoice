import { defineStore } from "pinia";

import { api, ApiError } from "@/api";
import type {
  EndingBlueprint,
  NarrationData,
  PlayOutcome,
  StoryBlueprint,
  StoryState,
  StorySummary,
} from "@/types";

export type GenerationStage = {
  key: string;
  label: string;
  state: "pending" | "active" | "done";
};

const DEFAULT_STAGES: GenerationStage[] = [
  { key: "request", label: "发送灵感", state: "pending" },
  { key: "model", label: "模型生成蓝图（约 10–30 秒）", state: "pending" },
  { key: "validate", label: "校验结构 + 故事规则", state: "pending" },
  { key: "save", label: "保存存档", state: "pending" },
];

function freshStages(): GenerationStage[] {
  return DEFAULT_STAGES.map((stage) => ({ ...stage }));
}

function errorText(error: unknown): string {
  return error instanceof ApiError ? error.label : String(error);
}

export const useStoryStore = defineStore("story", {
  state: () => ({
    stories: [] as StorySummary[],
    loadingList: false,
    /**
     * 当前打开的故事。blueprint 来自 /stories/{id}（不可变），state 来自 /state（可变进度）。
     * 两者分开存，避免把「规则算出来的数」和「模型写的故事」混成一个对象。
     */
    publicId: null as string | null,
    blueprint: null as StoryBlueprint | null,
    storyState: null as StoryState | null,
    endingKey: null as string | null,
    narration: null as NarrationData | null,
    /** 生成故事时的分阶段状态：让用户看到「到哪一步了」，而不是干转圈。 */
    stages: freshStages(),
    creating: false,
    playing: false,
    narrating: false,
    error: null as string | null,
    /** 上次「新建」用的输入：重试时不必让用户再打一遍。 */
    lastCreate: null as null | { inspiration: string; episodeCount: 3 | 5 },
    /** 上一次失败的动作，界面用它决定「重试」按钮重试什么。 */
    lastFailedAction: null as null | { kind: "create" } | { kind: "play"; choiceKey: string } | { kind: "narration" },
  }),

  getters: {
    currentEpisode(state) {
      const storyState = state.storyState;
      const blueprint = state.blueprint;
      if (!storyState || !blueprint) return null;
      const inProgress = storyState.episodes.find((episode) => episode.status === "in_progress");
      const number = inProgress
        ? inProgress.number
        : (storyState.episodes[storyState.episodes.length - 1]?.number ?? 1);
      return blueprint.episodes.find((episode) => episode.number === number) ?? blueprint.episodes[0] ?? null;
    },
    finished(state): boolean {
      const episodes = state.storyState?.episodes ?? [];
      return episodes.length > 0 && episodes.every((episode) => episode.status === "completed");
    },
    ending(state): EndingBlueprint | null {
      const key = state.endingKey;
      if (!key || !state.blueprint) return null;
      return state.blueprint.endings.find((ending) => ending.id === key) ?? null;
    },
  },

  actions: {
    async loadStories() {
      this.loadingList = true;
      try {
        const data = await api.listStories();
        this.stories = data.items;
      } catch (error) {
        this.error = errorText(error);
      } finally {
        this.loadingList = false;
      }
    },

    async createStory(inspiration: string, episodeCount: 3 | 5) {
      this.error = null;
      this.creating = true;
      this.lastFailedAction = null;
      this.lastCreate = { inspiration, episodeCount };
      this.stages = freshStages();
      this.stages[0].state = "active";
      const tick = window.setTimeout(() => {
        if (this.stages[1]) this.stages[1].state = "active";
      }, 800);
      try {
        const created = await api.createStory(inspiration, episodeCount);
        this.stages[1].state = "done";
        this.stages[2].state = "done";
        this.stages[3].state = "active";
        this.stages[3].state = "done";
        await this.openStory(created.public_id);
        await this.loadStories();
      } catch (error) {
        this.stages.forEach((stage) => {
          if (stage.state === "active") stage.state = "pending";
        });
        this.lastFailedAction = { kind: "create" };
        this.error = errorText(error);
      } finally {
        window.clearTimeout(tick);
        this.creating = false;
      }
    },

    async openStory(publicId: string) {
      this.error = null;
      try {
        const detail = await api.storyDetail(publicId);
        this.publicId = publicId;
        this.blueprint = detail.blueprint;
        this.endingKey = null;
        await this.refreshState();
      } catch (error) {
        this.error = errorText(error);
      }
    },

    async refreshState() {
      if (!this.publicId) return;
      const state = await api.storyState(this.publicId);
      this.storyState = state;
      this.narration = state.latest_narration;
    },

    async play(choiceKey: string) {
      if (!this.publicId || this.playing) return;
      this.error = null;
      this.playing = true;
      this.lastFailedAction = null;
      try {
        const outcome: PlayOutcome = await api.play(this.publicId, choiceKey);
        this.endingKey = outcome.ending_key;
        await this.refreshState();
        await this.loadStories();
        await this.narrate(outcome.sequence);
      } catch (error) {
        this.lastFailedAction = { kind: "play", choiceKey };
        this.error = errorText(error);
      } finally {
        this.playing = false;
      }
    },

    async narrate(sequence: number) {
      if (!this.publicId) return;
      this.narrating = true;
      this.lastFailedAction = null;
      try {
        this.narration = await api.narration(this.publicId, sequence);
      } catch (error) {
        // 推进已经成功、只是旁白没写出来：提示可以重试，不要把整局游戏判死。
        this.lastFailedAction = { kind: "narration" };
        this.error = `旁白没生成出来：${errorText(error)}`;
      } finally {
        this.narrating = false;
      }
    },

    async retryLastFailure() {
      const failed = this.lastFailedAction;
      if (!failed) return;
      if (failed.kind === "create" && this.lastCreate) {
        await this.createStory(this.lastCreate.inspiration, this.lastCreate.episodeCount);
      } else if (failed.kind === "play") await this.play(failed.choiceKey);
      else if (failed.kind === "narration" && this.storyState) {
        await this.narrate(this.storyState.last_sequence);
      }
    },

    backToList() {
      this.publicId = null;
      this.blueprint = null;
      this.storyState = null;
      this.narration = null;
      this.endingKey = null;
      this.error = null;
    },
  },
});
