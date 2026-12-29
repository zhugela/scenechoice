<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from "vue";

import { api, ApiError } from "@/api";
import BranchRoadmapSvg from "@/components/BranchRoadmapSvg.vue";
import CharacterAvatar from "@/components/CharacterAvatar.vue";
import type { CheckStoryPlanData, CollectedClue, ReachedEnding, StoryBlueprint, StoryState } from "@/types";
import { buildChronicle } from "@/utils/chronicle";
import { buildStoryShareUrl, copyShareUrl, copyText } from "@/utils/shareLink";

const props = defineProps<{
  open: boolean;
  blueprint: StoryBlueprint;
  storyState: StoryState;
  reachedEnding: ReachedEnding | null;
}>();
const emit = defineEmits<{ (event: "close"): void }>();
const checkerResult = ref<CheckStoryPlanData | null>(null);
const checkerLoading = ref(false);
const checkerError = ref("");
const exportStatus = ref("");
const shareStatus = ref("");
const notesStatus = ref("");

const chronicle = computed(() => buildChronicle(props.storyState.recent_state_changes, props.blueprint));
const currentEpisode = computed(() => {
  const active = props.storyState.episodes.find((episode) => episode.status === "in_progress");
  return props.blueprint.episodes.find((episode) => episode.number === (active?.number ?? 1)) ?? props.blueprint.episodes[0];
});
const unlockedIds = computed(() => new Set((props.storyState.unlocked_character_cards ?? []).map((card) => card.id)));
const checkerComplete = computed(() => {
  const result = checkerResult.value;
  return Boolean(result?.is_structurally_valid && result.is_playable_complete && result.dead_end_count === 0 && result.unreachable_ending_ids.length === 0);
});
const coverageRows = computed(() => Object.entries(checkerResult.value?.metric_coverage ?? {}).map(([id, range]) => ({
  id,
  name: props.blueprint.metrics.find((metric) => metric.id === id)?.name ?? id,
  ...range,
})));
const collectedClues = computed(() => props.storyState.collected_clues ?? null);
function clueLabel(clue: CollectedClue): string {
  if (typeof clue === "string") return clue;
  return clue.title || clue.name || clue.text || clue.description || "未命名线索";
}

async function runChecker(): Promise<void> {
  checkerLoading.value = true;
  checkerError.value = "";
  try {
    checkerResult.value = await api.checkStory(props.storyState.public_id);
  } catch (error) {
    checkerError.value = error instanceof Error ? error.message : "体检暂时失败，请稍后重试。";
  } finally {
    checkerLoading.value = false;
  }
}

function downloadJson(payload: unknown, filename: string): void {
  const blob = new Blob([JSON.stringify(payload, null, 2)], { type: "application/json;charset=utf-8" });
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  document.body.appendChild(link);
  link.click();
  link.remove();
  window.setTimeout(() => URL.revokeObjectURL(url), 1000);
}

async function exportStory(): Promise<void> {
  exportStatus.value = "";
  try {
    const payload = await api.exportStory(props.storyState.public_id);
    downloadJson(payload, `${props.blueprint.title || "scenechoice-story"}.json`);
    exportStatus.value = "剧本 JSON 已开始下载。";
  } catch (error) {
    if (error instanceof ApiError && error.status === 404) {
      downloadJson(props.blueprint, `${props.blueprint.title || "scenechoice-story"}.json`);
      exportStatus.value = "服务端导出接口暂不可用，已下载当前公开蓝图。";
      return;
    }
    exportStatus.value = "导出暂时失败，请稍后重试。";
  }
}
async function copyStoryShare(): Promise<void> {
  shareStatus.value = await copyShareUrl(buildStoryShareUrl(props.storyState.public_id));
}
async function copyNotes(): Promise<void> { const people = (props.blueprint.characters ?? []).map((character) => `- ${character.name} · ${character.role} · ${character.goal}`).join("\n"); const choices = chronicle.value.map((entry) => `- 第 ${entry.episodeNumber ?? "?"} 集：${entry.choiceText}`).join("\n"); notesStatus.value = await copyText(`# ${props.blueprint.title}\n\n${props.blueprint.logline}\n\n## 人物\n${people || "- 暂无公开人物"}\n\n## 本局选择\n${choices || "- 尚未作出选择"}`, "笔记已复制"); }

function onKeydown(event: KeyboardEvent): void {
  if (event.key === "Escape" && props.open) emit("close");
}

watch(() => props.open, (open) => {
  if (typeof document === "undefined") return;
  document.body.style.overflow = open ? "hidden" : "";
});
watch(() => props.storyState.public_id, () => {
  checkerResult.value = null;
  checkerError.value = "";
});

onMounted(() => document.addEventListener("keydown", onKeydown));
onBeforeUnmount(() => {
  document.removeEventListener("keydown", onKeydown);
  if (typeof document !== "undefined") document.body.style.overflow = "";
});
</script>

<template>
  <div v-if="open" class="drawer-layer" role="presentation" @click.self="emit('close')">
    <aside class="story-drawer" aria-label="剧本抽屉">
      <header class="drawer-head">
        <div>
          <span class="eyebrow">剧本</span>
          <h2>{{ blueprint.title }}</h2>
        </div>
        <button class="ghost" type="button" aria-label="关闭剧本抽屉" @click="emit('close')">×</button>
      </header>

      <section class="drawer-section">
        <p class="drawer-logline">{{ blueprint.logline }}</p>
        <p v-if="reachedEnding || storyState.status === 'completed'" class="drawer-status">本剧已完结</p>
        <template v-else-if="currentEpisode">
          <p><b>第 {{ currentEpisode.number }} 集目标</b><br />{{ currentEpisode.objective }}</p>
          <p><b>当前冲突</b><br />{{ currentEpisode.conflict }}</p>
        </template>
      </section>
      <p class="drawer-shortcuts">快捷键：1/2/3 选幕 · B 剧本抽屉 · Space 跳过幕卡</p>

      <section class="drawer-section checker-section" aria-label="全路径体检">
        <div class="checker-heading">
          <h3>全路径体检</h3>
          <span v-if="checkerResult" :class="checkerComplete ? 'checker-ok' : 'checker-warn'">
            {{ checkerComplete ? "0 死路 · 全结局可达" : "发现需要留意的路径" }}
          </span>
        </div>
        <button class="ghost checker-run" type="button" :disabled="checkerLoading" @click="runChecker">
          {{ checkerLoading ? "体检中…" : checkerResult ? "重新运行全路径体检" : "运行全路径体检" }}
        </button>
        <p v-if="checkerError" class="checker-error" role="status">{{ checkerError }}</p>
        <template v-if="checkerResult">
          <div class="checker-stats">
            <span>总路径 {{ checkerResult.total_paths }} 条</span>
            <span>死路 {{ checkerResult.dead_end_count }} 条</span>
            <span>不可达结局 {{ checkerResult.unreachable_ending_ids.length }} 个</span>
          </div>
          <div v-if="coverageRows.length" class="coverage-list">
            <div v-for="row in coverageRows" :key="row.id" class="coverage-row">
              <div><span>{{ row.name }}</span><b>{{ row.min_reached }} ~ {{ row.max_reached }}</b></div>
              <div class="coverage-track"><i :style="{ width: `${Math.max(0, Math.min(100, row.span))}%` }"></i></div>
            </div>
          </div>
          <BranchRoadmapSvg :result="checkerResult" :endings="blueprint.endings" :spoiler-safe="!reachedEnding && storyState.status !== 'completed'" />
          <p v-if="checkerResult.validator_issues.length" class="checker-error">{{ checkerResult.validator_issues.join("；") }}</p>
          <div v-if="storyState.status === 'completed' || reachedEnding" class="checker-detail">
            <p v-if="checkerResult.reachable_endings.length" class="muted">通关样本已在结局页按需展开。</p>
          </div>
          <p v-else class="muted">故事完结后才会展示结局标题与选择路径样本。</p>
        </template>
      </section>

      <section class="drawer-section">
        <h3>人物档案</h3>
        <div v-if="blueprint.characters?.length" class="drawer-characters">
          <article v-for="character in blueprint.characters" :key="character.id" class="drawer-character">
            <CharacterAvatar :id="character.id" :name="character.name" size="sm" />
            <div class="drawer-character-name">
              <strong>{{ character.name }}</strong>
              <span v-if="unlockedIds.has(character.id)" class="unlock-mark">🔓 底牌已揭晓</span>
            </div>
            <span class="muted">{{ character.role }}</span>
            <p>{{ character.goal }}</p>
            <div class="tag-row"><span v-for="tag in character.personality" :key="tag" class="tag">{{ tag }}</span></div>
          </article>
        </div>
        <p v-else class="muted">人物档案将在蓝图提供后显示。</p>
      </section>
      <section v-if="collectedClues !== null" class="drawer-section clue-bag" aria-label="证物袋">
        <h3>证物袋</h3>
        <ul v-if="collectedClues.length" class="clue-list">
          <li v-for="(clue, index) in collectedClues" :key="typeof clue === 'string' ? `${clue}-${index}` : clue.id ?? `${clueLabel(clue)}-${index}`">
            <span class="clue-mark">✦</span><span>{{ clueLabel(clue) }}</span>
            <small v-if="typeof clue !== 'string' && clue.episode_number">第 {{ clue.episode_number }} 集</small>
          </li>
        </ul>
        <p v-else class="muted">暂时还没有收集到线索。</p>
      </section>

      <section class="drawer-section drawer-export">
        <button class="ghost" type="button" @click="copyStoryShare">复制分享链接</button>
        <button class="ghost" type="button" @click="copyNotes">复制剧情笔记</button>
        <button class="ghost" type="button" @click="exportStory">导出剧本 JSON</button>
        <span v-if="exportStatus" class="muted" role="status">{{ exportStatus }}</span>
        <span v-if="shareStatus" class="muted" role="status">{{ shareStatus }}</span>
        <span v-if="notesStatus" class="muted" role="status">{{ notesStatus }}</span>
      </section>

      <section class="drawer-section">
        <h3>本局选择编年史</h3>
        <ol v-if="chronicle.length" class="chronicle-list">
          <li v-for="entry in chronicle" :key="`${entry.sequence}-${entry.choiceText}`">
            <span class="chronicle-episode">第 {{ entry.episodeNumber ?? "?" }} 集</span>
            <strong>{{ entry.choiceText }}</strong>
            <span v-if="entry.metricDeltas.length" class="delta-row">
              <span v-for="delta in entry.metricDeltas" :key="delta.metricId" :class="delta.delta >= 0 ? 'delta-up' : 'delta-down'">
                {{ delta.name }} {{ delta.label }}
              </span>
            </span>
          </li>
        </ol>
        <p v-else class="muted">作出第一个选择后，这里会记录你的剧情轨迹。</p>
      </section>
    </aside>
  </div>
</template>

