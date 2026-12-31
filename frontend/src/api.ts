import type {
  ApiEnvelope,
  CheckStoryPlanData,
  ForkStoryOutcome,
  NarrationData,
  PlayOutcome,
  StoryDetail,
  StoryState,
  StoryPresetSummary,
  StorySummary,
  StoryBlueprint,
} from "@/types";
import { getActiveApiKey } from "@/utils/apiKeyStorage";

/** 后端统一的错误信封（状态码 + 业务码），界面上要原样显示给用户看。 */
export class ApiError extends Error {
  constructor(
    readonly status: number,
    readonly code: number,
    message: string,
  ) {
    super(message);
    this.name = "ApiError";
  }

  get label(): string {
    if (this.status === 429 || this.code === 42901) return "操作太快了，请稍等几秒再试。";
    if (this.code === 50301) return "服务端暂未配置默认 DeepSeek 密钥，请填写自己的 Key 后重试。";
    return `[${this.status}/${this.code}] ${this.message}`;
  }
}

const modelHeaders = (): HeadersInit | undefined => {
  const apiKey = getActiveApiKey();
  return apiKey ? { "X-DeepSeek-API-Key": apiKey } : undefined;
};

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const headers = new Headers(init?.headers);
  if (init?.body !== undefined && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }

  let response: Response;
  try {
    response = await fetch(path, {
      ...init,
      headers,
    });
  } catch (cause) {
    // 断网 / 后端没起：这属于「可恢复错误」，界面要能重试。
    throw new ApiError(0, 0, `连不上服务：${String((cause as Error).message ?? cause)}`);
  }
  let body: ApiEnvelope<T> | null = null;
  try {
    body = (await response.json()) as ApiEnvelope<T>;
  } catch {
    // 非 JSON 响应，交给下面按状态码抛
  }
  if (!response.ok || !body || body.code !== 0) {
    throw new ApiError(
      response.status,
      body?.code ?? response.status,
      body?.message || response.statusText || "请求失败",
    );
  }
  return body.data;
}

export const api = {
  listStories: (limit = 20) => request<{ items: StorySummary[] }>(`/api/stories?limit=${limit}`),
  listPresets: async (): Promise<StoryPresetSummary[]> => {
    try {
      const data = await request<{ items: StoryPresetSummary[] }>("/api/stories/presets");
      return data.items;
    } catch (error) {
      if (error instanceof ApiError && error.status === 404) return [];
      // 404 表示后端尚未提供预置接口，可以静默降级。其他错误必须交给 store，
      // 这样页面才能显示失败提示并保留重试/继续创作路径。
      throw error;
    }
  },
  startPreset: (presetId: string) =>
    request<StorySummary>(`/api/stories/presets/${encodeURIComponent(presetId)}/start`, {
      method: "POST",
    }),
  createStory: (inspiration: string, episodeCount: 3 | 5) =>
    request<StorySummary>("/api/stories", {
      method: "POST",
      headers: modelHeaders(),
      body: JSON.stringify({ inspiration, episode_count: episodeCount }),
    }),
  storyDetail: (publicId: string) =>
    request<StoryDetail>(`/api/stories/${encodeURIComponent(publicId)}`),
  storyState: (publicId: string) =>
    request<StoryState>(`/api/stories/${encodeURIComponent(publicId)}/state`),
  play: (publicId: string, choiceKey: string) =>
    request<PlayOutcome>(`/api/stories/${encodeURIComponent(publicId)}/play`, {
      method: "POST",
      body: JSON.stringify({ choice_key: choiceKey }),
    }),
  narration: (publicId: string, sequence: number) =>
    request<NarrationData>(
      `/api/stories/${encodeURIComponent(publicId)}/narrations/${sequence}`,
      { method: "POST", headers: modelHeaders() },
    ),
  action: (publicId: string, mode: "do" | "say" | "story" | "see", text: string) =>
    request<NarrationData>(`/api/stories/${encodeURIComponent(publicId)}/actions`, {
      method: "POST", headers: (() => { const key = getActiveApiKey(); return key ? { "X-DeepSeek-API-Key": key } : undefined; })(), body: JSON.stringify({ mode, text }),
    }),
  forkStory: (publicId: string, fromEpisode: number) =>
    request<ForkStoryOutcome>(`/api/stories/${encodeURIComponent(publicId)}/fork`, {
      method: "POST",
      body: JSON.stringify({ from_episode: fromEpisode }),
    }),
  checkBlueprint: (blueprint: StoryBlueprint) =>
    request<CheckStoryPlanData>("/api/story-plans/check", {
      method: "POST",
      body: JSON.stringify({ blueprint }),
    }),
  checkStory: (publicId: string) =>
    request<CheckStoryPlanData>(`/api/stories/${encodeURIComponent(publicId)}/check`),
  exportStory: (publicId: string) =>
    request<unknown>(`/api/stories/${encodeURIComponent(publicId)}/export`),
};
