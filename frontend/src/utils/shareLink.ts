function baseUrl(): URL | null {
  if (typeof window === "undefined") return null;
  return new URL(window.location.href);
}

export function buildStoryShareUrl(publicId: string): string {
  const url = baseUrl();
  if (!url) return `?story=${encodeURIComponent(publicId)}`;
  url.search = `?story=${encodeURIComponent(publicId)}`;
  url.hash = "";
  return url.toString();
}

export function buildPresetShareUrl(presetId: string): string {
  const url = baseUrl();
  if (!url) return `?preset=${encodeURIComponent(presetId)}`;
  url.search = `?preset=${encodeURIComponent(presetId)}`;
  url.hash = "";
  return url.toString();
}

export function readLaunchTarget(): { storyId: string | null; presetId: string | null } {
  const url = baseUrl();
  if (!url) return { storyId: null, presetId: null };
  return {
    storyId: url.searchParams.get("story"),
    presetId: url.searchParams.get("preset"),
  };
}

export function syncStoryUrl(publicId: string | null): void {
  const url = baseUrl();
  if (!url) return;
  url.searchParams.delete("story");
  url.searchParams.delete("preset");
  url.hash = "";
  if (publicId) url.searchParams.set("story", publicId);
  window.history.replaceState(null, "", `${url.pathname}${url.search}`);
}

export async function copyText(text: string, successLabel: string): Promise<string> {
  try {
    if (typeof navigator !== "undefined" && navigator.clipboard?.writeText) {
      await navigator.clipboard.writeText(text);
      return successLabel;
    }
  } catch {
    // 受限浏览器保持温和降级。
  }
  return "当前环境无法自动复制，请直接复制地址栏链接";
}

export async function copyShareUrl(url: string): Promise<string> { return copyText(url, "链接已复制"); }
export function buildEndingShareText(input: { storyTitle: string; endingTitle: string; endingCategory: string; completedEpisodes: number; publicId: string; clueProgress?: { collected: number; total: number } | null }): string {
  const clue = input.clueProgress ? ` · 线索回收 ${input.clueProgress.collected}/${input.clueProgress.total}` : "";
  return `我在《${input.storyTitle}》达成了「${input.endingTitle}」结局（${input.endingCategory}）\n完成 ${input.completedEpisodes} 集${clue}\n${buildStoryShareUrl(input.publicId)}`;
}
