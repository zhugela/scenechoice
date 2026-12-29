import { ApiError } from "@/api";
import type { ApiEnvelope, StoryBlueprint } from "@/types";
import { getActiveApiKey } from "@/utils/apiKeyStorage";

export async function repairBlueprint(blueprint: StoryBlueprint): Promise<StoryBlueprint> {
  const apiKey = getActiveApiKey();
  let response: Response;
  try {
    response = await fetch("/api/story-plans/repair", {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        ...(apiKey ? { "X-DeepSeek-API-Key": apiKey } : {}),
      },
      body: JSON.stringify({ blueprint }),
    });
  } catch (error) {
    throw new ApiError(0, 0, error instanceof Error ? error.message : "修复服务暂时不可用。 ");
  }
  let body: ApiEnvelope<StoryBlueprint> | null = null;
  try {
    body = await response.json() as ApiEnvelope<StoryBlueprint>;
  } catch {
    body = null;
  }
  if (!response.ok || !body || body.code !== 0) {
    const message = response.status === 404
      ? "后端 AI 修复接口尚未就绪，请稍后再试。"
      : body?.message || response.statusText || "蓝图修复失败，请稍后重试。";
    throw new ApiError(response.status, body?.code ?? response.status, message);
  }
  return body.data;
}
