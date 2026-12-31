import { api } from "@/api";
import type { NarrationData } from "@/types";
import { getActiveApiKey } from "@/utils/apiKeyStorage";

export async function streamNarration(publicId: string, sequence: number, onDelta: (delta: string) => void, signal?: AbortSignal): Promise<NarrationData> {
  const headers: Record<string, string> = { "Content-Type": "application/json" };
  const key = getActiveApiKey();
  if (key) headers["X-DeepSeek-API-Key"] = key;
  let response: Response;
  try { response = await fetch(`/api/stories/${encodeURIComponent(publicId)}/narration/stream`, { method: "POST", headers, body: JSON.stringify({ sequence }), signal }); }
  catch (error) { if (signal?.aborted) throw error; return api.narration(publicId, sequence); }
  if (response.status === 404 || response.status === 405 || !response.headers.get("content-type")?.includes("text/event-stream") || !response.body) return api.narration(publicId, sequence);
  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  let finalData: NarrationData | null = null;
  const consume = (line: string) => { if (!line.startsWith("data:")) return; try { const payload = JSON.parse(line.slice(5).trim()) as { delta?: string; done?: boolean } & Partial<NarrationData>; if (payload.delta) onDelta(payload.delta); if (payload.done || payload.text) finalData = payload as NarrationData; } catch { /* ignore malformed event */ } };
  while (true) { const { value, done } = await reader.read(); if (done) break; buffer += decoder.decode(value, { stream: true }); const lines = buffer.split("\n"); buffer = lines.pop() ?? ""; lines.forEach(consume); }
  if (buffer) consume(buffer);
  return finalData ?? api.narration(publicId, sequence);
}
