export interface EndingPosterMetric {
  name: string;
  value: number;
}

export interface EndingPosterInput {
  storyTitle: string;
  genre: string;
  endingCategory: string;
  endingTitle: string;
  endingSummary: string;
  metrics: EndingPosterMetric[];
  completedEpisodes: number;
  clueProgress?: { collected: number; total: number } | null;
}

const WIDTH = 750;
const HEIGHT = 1200;
const CATEGORY_LABELS: Record<string, string> = {
  low: "低线结局",
  high: "高线结局",
  mixed: "混合结局",
};

function categoryLabel(category: string): string {
  return CATEGORY_LABELS[category] ?? category;
}

function drawWrappedText(
  context: CanvasRenderingContext2D,
  text: string,
  x: number,
  y: number,
  maxWidth: number,
  lineHeight: number,
  maxLines: number,
): number {
  const characters = Array.from(text);
  const lines: string[] = [];
  let line = "";
  for (const character of characters) {
    const candidate = line + character;
    if (line && context.measureText(candidate).width > maxWidth) {
      lines.push(line);
      line = character;
    } else {
      line = candidate;
    }
  }
  if (line || lines.length === 0) lines.push(line);

  const visible = lines.slice(0, maxLines);
  if (lines.length > maxLines) {
    let clipped = visible[maxLines - 1] ?? "";
    while (clipped && context.measureText(`${clipped}…`).width > maxWidth) {
      clipped = clipped.slice(0, -1);
    }
    visible[maxLines - 1] = `${clipped}…`;
  }
  visible.forEach((entry, index) => context.fillText(entry, x, y + index * lineHeight));
  return y + visible.length * lineHeight;
}

function drawPoster(input: EndingPosterInput): HTMLCanvasElement | null {
  const canvas = document.createElement("canvas");
  canvas.width = WIDTH;
  canvas.height = HEIGHT;
  const context = canvas.getContext("2d");
  if (!context) return null;

  const gradient = context.createLinearGradient(0, 0, WIDTH, HEIGHT);
  gradient.addColorStop(0, "#101922");
  gradient.addColorStop(1, "#253c42");
  context.fillStyle = gradient;
  context.fillRect(0, 0, WIDTH, HEIGHT);
  context.fillStyle = "#f5d58a";
  context.fillRect(52, 58, 646, 4);

  context.fillStyle = "#f7f4ec";
  context.font = "600 28px sans-serif";
  context.fillText(input.genre || "剧本故事", 58, 112);
  context.font = "700 58px sans-serif";
  drawWrappedText(context, input.storyTitle, 58, 188, 634, 70, 2);

  context.fillStyle = "#f5d58a";
  context.font = "600 26px sans-serif";
  context.fillText(categoryLabel(input.endingCategory), 58, 350);
  context.fillStyle = "#f7f4ec";
  context.font = "700 44px sans-serif";
  let cursorY = drawWrappedText(context, input.endingTitle, 58, 425, 634, 54, 2);

  context.fillStyle = "#d4dde0";
  context.font = "26px sans-serif";
  cursorY = drawWrappedText(context, input.endingSummary, 58, cursorY + 30, 634, 36, 4);

  context.fillStyle = "#f7f4ec";
  context.font = "600 28px sans-serif";
  context.fillText("最终指标", 58, Math.max(cursorY + 64, 710));
  const metricStart = Math.max(cursorY + 112, 770);
  const metricBottom = 1040;
  const metrics = input.metrics.slice(0, 6);
  const minimumMetricPitch = 42;
  const visibleMetricCount = Math.min(
    metrics.length,
    Math.max(0, Math.floor((metricBottom - metricStart) / minimumMetricPitch)),
  );
  const metricPitch = visibleMetricCount
    ? Math.min(64, (metricBottom - metricStart) / visibleMetricCount)
    : 0;
  metrics.slice(0, visibleMetricCount).forEach((metric, index) => {
    const metricY = metricStart + index * metricPitch;
    const value = Math.max(0, Math.min(100, metric.value));
    context.fillStyle = "#d4dde0";
    context.font = "24px sans-serif";
    context.fillText(metric.name, 58, metricY);
    context.fillText(String(metric.value), 630, metricY);
    context.fillStyle = "#41545b";
    context.fillRect(58, metricY + 14, 634, 12);
    context.fillStyle = "#f5d58a";
    context.fillRect(58, metricY + 14, 634 * (value / 100), 12);
  });

  context.fillStyle = "#f5d58a";
  context.font = "600 28px sans-serif";
  context.fillText(`共完成 ${input.completedEpisodes} 集 · 已达成结局`, 58, 1096);
  if (input.clueProgress && input.clueProgress.total > 0) context.fillText(`伏笔回收 ${input.clueProgress.collected} / ${input.clueProgress.total}`, 58, 1128);
  context.fillStyle = "#b8c4c7";
  context.font = "22px sans-serif";
  context.fillText("幕择 SceneChoice", 58, 1152);
  return canvas;
}

function downloadCanvas(canvas: HTMLCanvasElement): Promise<void> {
  return new Promise((resolve, reject) => {
    const downloadHref = (href: string, objectUrl = false): void => {
      const link = document.createElement("a");
      link.href = href;
      link.download = "scenechoice-ending.png";
      document.body?.appendChild(link);
      link.click();
      link.remove();
      if (objectUrl) {
        window.setTimeout(() => URL.revokeObjectURL(href), 1000);
      }
      resolve();
    };
    const downloadBlob = (blob: Blob): void => {
      downloadHref(URL.createObjectURL(blob), true);
    };
    const downloadDataUrl = (): void => {
      downloadHref(canvas.toDataURL("image/png"));
    };
    if (canvas.toBlob) {
      canvas.toBlob((blob) => {
        try {
          if (blob) downloadBlob(blob);
          else downloadDataUrl();
        } catch (error) {
          reject(error);
        }
      }, "image/png");
      return;
    }
    try {
      downloadDataUrl();
    } catch (error) {
      reject(error);
    }
  });
}

export async function exportEndingPoster(input: EndingPosterInput): Promise<string> {
  try {
    const canvas = drawPoster(input);
    if (!canvas) return "当前环境不支持海报导出";
    await downloadCanvas(canvas);
    return "已开始下载结局海报";
  } catch {
    return "结局海报导出失败，请稍后重试";
  }
}
