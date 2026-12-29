<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from "vue";

import { api } from "@/api";
import BranchRoadmapSvg from "@/components/BranchRoadmapSvg.vue";
import type { CheckStoryPlanData, PathStep, StoryBlueprint } from "@/types";
import type { RoadmapIssue } from "@/components/BranchRoadmapSvg.vue";
import { repairBlueprint } from "@/utils/blueprintRepair";

const props = defineProps<{ open: boolean; currentBlueprint?: StoryBlueprint | null }>();
const emit = defineEmits<{ (event: "close"): void }>();
const rawJson = ref("");
const result = ref<CheckStoryPlanData | null>(null);
const checkedBlueprint = ref<StoryBlueprint | null>(null);
const error = ref("");
const loading = ref(false);
const repairing = ref(false);
const repairError = ref("");
const repairSummary = ref("");
const selectedIssue = ref<RoadmapIssue | null>(null);
const jsonEditor = ref<HTMLTextAreaElement | null>(null);
const fileInput = ref<HTMLInputElement | null>(null);
const canRepair = computed(() => Boolean(result.value && (result.value.dead_end_count > 0 || result.value.unreachable_ending_ids.length > 0 || result.value.validator_issues.length > 0)));
function importJsonFile(event: Event): void {
  const input = event.target as HTMLInputElement;
  const file = input.files?.[0];
  if (!file) return;
  if (file.size > 512 * 1024) { error.value = "文件超过 512KB，请精简后再导入"; input.value = ""; return; }
  const reader = new FileReader();
  reader.onload = () => { rawJson.value = String(reader.result ?? ""); result.value = null; checkedBlueprint.value = null; error.value = ""; repairError.value = ""; repairSummary.value = ""; selectedIssue.value = null; input.value = ""; };
  reader.onerror = () => { error.value = "文件读取失败，请重试。"; input.value = ""; };
  reader.readAsText(file);
}
function formatJson(): void { try { rawJson.value = JSON.stringify(JSON.parse(rawJson.value), null, 2); error.value = ""; } catch { error.value = "JSON 格式不正确，请检查引号、逗号和括号。"; } }
function clearChecker(): void { rawJson.value = ""; result.value = null; checkedBlueprint.value = null; error.value = ""; repairError.value = ""; repairSummary.value = ""; selectedIssue.value = null; }
function importCurrentBlueprint(): void { if (!props.currentBlueprint) return; rawJson.value = JSON.stringify(props.currentBlueprint, null, 2); result.value = null; error.value = ""; repairError.value = ""; repairSummary.value = ""; selectedIssue.value = null; }

function close(): void { emit("close"); }
function onKeydown(event: KeyboardEvent): void {
  if (event.key === "Escape" && props.open) close();
}
function formatPath(path: PathStep[]): string {
  return path.map((step) => `第 ${step.episode_number} 集：${step.choice_text}`).join(" → ");
}
function isPlainObject(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}
async function selectIssue(issue: RoadmapIssue): Promise<void> {
  selectedIssue.value = issue;
  const start = rawJson.value.indexOf(issue.searchText) >= 0
    ? rawJson.value.indexOf(issue.searchText)
    : rawJson.value.indexOf(issue.id);
  if (start < 0) {
    error.value = `未在 JSON 中找到「${issue.label}」对应片段。`;
    return;
  }
  await nextTick();
  jsonEditor.value?.focus();
  jsonEditor.value?.setSelectionRange(start, start + (issue.searchText.length || issue.id.length));
}
async function repairCurrentBlueprint(): Promise<void> {
  if (!checkedBlueprint.value || !result.value) return;
  repairing.value = true;
  repairError.value = "";
  const beforeDeadEnds = result.value.dead_end_count;
  const beforeUnreachable = result.value.unreachable_ending_ids.length;
  try {
    const repaired = await repairBlueprint(checkedBlueprint.value);
    rawJson.value = JSON.stringify(repaired, null, 2);
    repairSummary.value = `死路 ${beforeDeadEnds} → 体检刷新中 · 不可达结局 ${beforeUnreachable} → 体检刷新中`;
    await runCheck();
    if (result.value) repairSummary.value = `死路 ${beforeDeadEnds} → ${result.value.dead_end_count} · 不可达结局 ${beforeUnreachable} → ${result.value.unreachable_ending_ids.length}`;
  } catch (cause) {
    repairError.value = cause instanceof Error ? cause.message : "AI 修复暂时失败，请稍后重试。";
  } finally {
    repairing.value = false;
  }
}
async function runCheck(): Promise<void> {
  error.value = "";
  repairError.value = "";
  selectedIssue.value = null;
  result.value = null;
  checkedBlueprint.value = null;
  if (!rawJson.value.trim()) {
    error.value = "请先粘贴 StoryBlueprint JSON。";
    return;
  }
  let parsed: unknown;
  try {
    parsed = JSON.parse(rawJson.value);
  } catch {
    error.value = "JSON 格式不正确，请检查引号、逗号和括号。";
    return;
  }
  if (!isPlainObject(parsed)) {
    error.value = "请输入一个 StoryBlueprint 对象。";
    return;
  }
  loading.value = true;
  try {
    checkedBlueprint.value = parsed as unknown as StoryBlueprint;
    result.value = await api.checkBlueprint(checkedBlueprint.value);
  } catch (cause) {
    error.value = cause instanceof Error ? cause.message : "体检暂时失败，请稍后重试。";
  } finally {
    loading.value = false;
  }
}
watch(() => rawJson.value, () => { if (error.value) error.value = ""; });
watch(() => props.open, (open) => {
  if (typeof document !== "undefined") document.body.style.overflow = open ? "hidden" : "";
}, { immediate: true });
onMounted(() => document.addEventListener("keydown", onKeydown));
onBeforeUnmount(() => {
  document.removeEventListener("keydown", onKeydown);
  document.body.style.overflow = "";
});
</script>

<template>
  <div v-if="open" class="checker-layer" role="presentation" @click.self="close">
    <section class="checker-dialog" role="dialog" aria-modal="true" aria-label="蓝图体检">
      <header class="checker-dialog-head">
        <div><span class="eyebrow">工具</span><h2>蓝图体检</h2></div>
        <button class="ghost" type="button" aria-label="关闭蓝图体检" @click="close">×</button>
      </header>
      <p class="checker-dialog-copy">粘贴 StoryBlueprint JSON，检查全路径可玩性、死路和结局可达性。</p>
      <div class="checker-toolbar"><button class="ghost" type="button" @click="formatJson">格式化 JSON</button><button class="ghost" type="button" @click="clearChecker">清空</button><button v-if="props.currentBlueprint" class="ghost" type="button" @click="importCurrentBlueprint">从当前存档导入</button><button class="ghost" type="button" @click="fileInput?.click()">导入 .json 文件</button><input ref="fileInput" class="sr-only" type="file" accept=".json,application/json" @change="importJsonFile" /></div>
      <textarea ref="jsonEditor" v-model="rawJson" class="checker-json" aria-label="StoryBlueprint JSON" placeholder="在这里粘贴 JSON…" />
      <button class="primary checker-submit" type="button" :disabled="loading" @click="runCheck">{{ loading ? "仿真中…" : "运行全路径仿真" }}</button>
      <p v-if="error" class="checker-error" role="status">{{ error }}</p>
      <template v-if="result">
        <div class="checker-badge" :class="result.is_structurally_valid && result.is_playable_complete && result.dead_end_count === 0 && result.unreachable_ending_ids.length === 0 ? 'checker-ok' : 'checker-warn'">
          {{ result.is_structurally_valid && result.is_playable_complete && result.dead_end_count === 0 && result.unreachable_ending_ids.length === 0 ? "0 死路 · 全结局可达" : "发现需要留意的路径" }}
        </div>
        <div class="checker-stats"><span>总路径 {{ result.total_paths }} 条</span><span>死路 {{ result.dead_end_count }} 条</span><span>不可达结局 {{ result.unreachable_ending_ids.length }} 个</span></div>
        <BranchRoadmapSvg :result="result" :endings="checkedBlueprint?.endings ?? []" @select-issue="selectIssue" />
        <div v-if="selectedIssue" class="issue-hint"><strong>{{ selectedIssue.label }}</strong><span>{{ selectedIssue.hint }}</span></div>
        <button v-if="canRepair" class="primary repair-button" type="button" :disabled="repairing" @click="repairCurrentBlueprint">{{ repairing ? "AI 修复中…" : "✨ AI 一键修复死路" }}</button>
        <p v-if="repairError" class="checker-error" role="status">{{ repairError }}</p>
        <p v-if="repairSummary" class="muted repair-summary" role="status">{{ repairSummary }}</p>
        <div v-if="result.validator_issues.length" class="checker-result-block"><h3>静态校验问题</h3><ul><li v-for="issue in result.validator_issues" :key="issue">{{ issue }}</li></ul></div>
        <div v-if="result.dead_end_samples.length" class="checker-result-block"><h3>死路样本</h3><ol><li v-for="(sample, index) in result.dead_end_samples" :key="index">{{ formatPath(sample.sample_path) || "未形成选择路径" }}</li></ol></div>
        <div class="checker-result-block"><h3>可达结局</h3><p v-if="!result.reachable_endings.length" class="muted">暂无可达结局。</p><ul v-else><li v-for="ending in result.reachable_endings" :key="ending.ending_id"><strong>{{ ending.ending_id }}</strong> · 命中 {{ Math.round(ending.hit_rate * 100) }}%（{{ ending.hit_count }} 次）<br /><span class="muted">{{ formatPath(ending.sample_path) }}</span></li></ul></div>
        <div v-if="result.unreachable_ending_ids.length" class="checker-result-block"><h3>不可达假结局</h3><p>{{ result.unreachable_ending_ids.join("、") }}</p></div>
        <div v-if="Object.keys(result.metric_coverage).length" class="checker-result-block"><h3>指标覆盖区间</h3><ul><li v-for="(range, id) in result.metric_coverage" :key="id">{{ id }}：{{ range.min_reached }} ~ {{ range.max_reached }}（跨度 {{ range.span }}）</li></ul></div>
      </template>
    </section>
  </div>
</template>
