import type {
  ApiEnvelope,
  NarrationData,
  PlayOutcome,
  StoryDetail,
  StoryState,
  StorySummary,
} from "@/types";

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
    return `[${this.status}/${this.code}] ${this.message}`;
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let response: Response;
  try {
    response = await fetch(path, {
      headers: { "Content-Type": "application/json" },
      ...init,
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
      body?.message ?? response.statusText ?? "请求失败",
    );
  }
  return body.data;
}

export const api = {
  listStories: (limit = 20) => request<{ items: StorySummary[] }>(`/api/stories?limit=${limit}`),
  createStory: (inspiration: string, episodeCount: 3 | 5) =>
    request<StorySummary>("/api/stories", {
      method: "POST",
      body: JSON.stringify({ inspiration, episode_count: episodeCount }),
    }),
  storyDetail: (publicId: string) => request<StoryDetail>(`/api/stories/${publicId}`),
  storyState: (publicId: string) => request<StoryState>(`/api/stories/${publicId}/state`),
  play: (publicId: string, choiceKey: string) =>
    request<PlayOutcome>(`/api/stories/${publicId}/play`, {
      method: "POST",
      body: JSON.stringify({ choice_key: choiceKey }),
    }),
  narration: (publicId: string, sequence: number) =>
    request<NarrationData>(`/api/stories/${publicId}/narrations/${sequence}`),
};
