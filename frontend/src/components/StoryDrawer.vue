<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from "vue";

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
type ArchiveTab = "characters" | "clues" | "chapters" | "endings";
const archiveTabs: { id: ArchiveTab; label: string }[] = [
  { id: "characters", label: "角色" },
  { id: "clues", label: "线索" },
  { id: "chapters", label: "章节" },
  { id: "endings", label: "结局" },
];
const activeTab = ref<ArchiveTab>("characters");
const drawerCloseButton = ref<HTMLButtonElement | null>(null);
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
const characterRows = computed(() => (props.blueprint.characters ?? []).map((character) => ({
  ...character,
  unlockedCard: (props.storyState.unlocked_character_cards ?? []).find((card) => card.id === character.id) ?? null,
})));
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
const clueProgress = computed(() => props.storyState.clue_progress ?? (
  collectedClues.value ? { collected: collectedClues.value.length, total: collectedClues.value.length } : null
));
const currentEpisodeNumber = computed(() => currentEpisode.value?.number ?? 1);
const chapterRows = computed(() => props.blueprint.episodes.map((episode) => {
  const state = props.storyState.episodes.find((item) => item.number === episode.number);
  const status = state?.status === "completed" || (!state && episode.number < currentEpisodeNumber.value)
    ? "completed"
    : state?.status === "in_progress" || episode.number === currentEpisodeNumber.value
      ? "current"
      : "locked";
  return { ...episode, status } as const;
}));
const achievedEndingKey = computed(() => props.reachedEnding?.ending_key ?? props.storyState.reached_ending?.ending_key ?? null);
const endingRows = computed(() => props.blueprint.endings.map((ending) => ({
  ...ending,
  achieved: ending.id === achievedEndingKey.value,
})));
const achievedEndingCount = computed(() => endingRows.value.filter((ending) => ending.achieved).length);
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

function activateTab(tab: ArchiveTab, focus = false): void {
  activeTab.value = tab;
  if (focus) {
    void nextTick(() => document.querySelector<HTMLButtonElement>(`[data-archive-tab="${tab}"]`)?.focus());
  }
}

function onKeydown(event: KeyboardEvent): void {
  if (!props.open) return;
  if (event.key === "Escape") {
    emit("close");
    return;
  }
  if (event.key === "Tab") {
    const dialog = document.querySelector<HTMLElement>(".story-drawer");
    const focusable = dialog
      ? Array.from(dialog.querySelectorAll<HTMLElement>("button, [href], input, select, textarea, [tabindex]:not([tabindex='-1'])"))
        .filter((element) => !element.hasAttribute("disabled") && element.getClientRects().length > 0)
      : [];
    if (!focusable.length) return;
    const first = focusable[0];
    const last = focusable[focusable.length - 1];
    if (!dialog?.contains(document.activeElement)) {
      event.preventDefault();
      first.focus();
    } else if (event.shiftKey && document.activeElement === first) {
      event.preventDefault();
      last.focus();
    } else if (!event.shiftKey && document.activeElement === last) {
      event.preventDefault();
      first.focus();
    }
    return;
  }
  const target = event.target as HTMLElement | null;
  const tab = target?.dataset.archiveTab as ArchiveTab | undefined;
  if (!tab) return;
  const index = archiveTabs.findIndex((item) => item.id === tab);
  let nextIndex = index;
  if (event.key === "ArrowRight" || event.key === "ArrowDown") nextIndex = (index + 1) % archiveTabs.length;
  if (event.key === "ArrowLeft" || event.key === "ArrowUp") nextIndex = (index - 1 + archiveTabs.length) % archiveTabs.length;
  if (event.key === "Home") nextIndex = 0;
  if (event.key === "End") nextIndex = archiveTabs.length - 1;
  if (nextIndex !== index) {
    event.preventDefault();
    activateTab(archiveTabs[nextIndex].id, true);
  }
}

watch(() => props.open, (open) => {
  if (typeof document === "undefined") return;
  document.body.style.overflow = open ? "hidden" : "";
  if (open) void nextTick(() => drawerCloseButton.value?.focus());
});
watch(() => props.storyState.public_id, () => {
  activeTab.value = "characters";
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
    <aside class="story-drawer" role="dialog" aria-modal="true" aria-labelledby="archive-title">
      <header class="drawer-head">
        <div>
          <span class="eyebrow">剧情档案馆</span>
          <h2 id="archive-title">{{ blueprint.title }}</h2>
        </div>
        <button ref="drawerCloseButton" class="ghost" type="button" aria-label="关闭剧情档案馆" @click="emit('close')">×</button>
      </header>

      <section class="drawer-section">
        <p class="drawer-logline">{{ blueprint.logline }}</p>
        <p v-if="reachedEnding || storyState.status === 'completed'" class="drawer-status">本剧已完结</p>
        <template v-else-if="currentEpisode">
          <p><b>第 {{ currentEpisode.number }} 集目标</b><br />{{ currentEpisode.objective }}</p>
          <p><b>当前冲突</b><br />{{ currentEpisode.conflict }}</p>
        </template>
      </section>
      <p class="drawer-shortcuts">快捷键：1/2/3 选幕 · B 剧本抽屉 · Space 跳过幕卡 · Esc 关闭 · 方向键切换分页</p>

      <nav class="archive-tabs" role="tablist" aria-label="剧情档案分类">
        <button
          v-for="tab in archiveTabs"
          :id="`archive-tab-${tab.id}`"
          :key="tab.id"
          class="archive-tab"
          type="button"
          role="tab"
          :data-archive-tab="tab.id"
          :aria-selected="activeTab === tab.id"
          :aria-controls="`archive-panel-${tab.id}`"
          :tabindex="activeTab === tab.id ? 0 : -1"
          @click="activateTab(tab.id)"
        >{{ tab.label }}</button>
      </nav>

      <section v-show="activeTab === 'characters'" id="archive-panel-characters" class="drawer-section archive-panel" role="tabpanel" tabindex="0" aria-labelledby="archive-tab-characters">
        <h3>角色档案</h3>
        <div v-if="characterRows.length" class="drawer-characters">
          <article v-for="character in characterRows" :key="character.id" class="drawer-character archive-character">
            <CharacterAvatar :id="character.id" :name="character.name" size="sm" />
            <div class="drawer-character-name">
              <strong>{{ character.name }}</strong>
              <span class="unlock-mark">{{ character.unlockedCard ? "🔓 底牌已揭晓" : "公开档案" }}</span>
            </div>
            <span class="muted">{{ character.role }}</span>
            <p><b>目标</b>{{ character.goal }}</p>
            <div class="tag-row"><span v-for="tag in character.personality" :key="tag" class="tag">{{ tag }}</span></div>
            <p class="archive-hidden"><b>隐藏信息</b>{{ character.unlockedCard?.hidden_truth ?? "尚未解锁，完成相关结局后查看。" }}</p>
          </article>
        </div>
        <p v-else class="muted archive-empty">当前故事没有公开角色资料。</p>
      </section>

      <section v-show="activeTab === 'clues'" id="archive-panel-clues" class="drawer-section archive-panel" role="tabpanel" tabindex="0" aria-labelledby="archive-tab-clues">
        <h3>线索回收 · 证物袋</h3>
        <p v-if="clueProgress" class="archive-progress">已收集 {{ clueProgress.collected }} / {{ clueProgress.total }} 条线索</p>
        <ul v-if="collectedClues?.length" class="clue-list">
          <li v-for="(clue, index) in collectedClues" :key="typeof clue === 'string' ? `${clue}-${index}` : clue.id ?? `${clueLabel(clue)}-${index}`">
            <span class="clue-mark">✦</span><span>{{ clueLabel(clue) }}</span>
            <small v-if="typeof clue !== 'string' && clue.episode_number">第 {{ clue.episode_number }} 集</small>
          </li>
        </ul>
        <p v-else class="muted archive-empty">暂时还没有收集到线索，继续探索后会在这里留下记录。</p>
      </section>

      <section v-show="activeTab === 'chapters'" id="archive-panel-chapters" class="drawer-section archive-panel" role="tabpanel" tabindex="0" aria-labelledby="archive-tab-chapters">
        <h3>章节进度</h3>
        <ol class="archive-chapter-list">
          <li v-for="chapter in chapterRows" :key="chapter.number" class="archive-chapter" :data-status="chapter.status">
            <span class="archive-chapter-index">第 {{ chapter.number }} 集</span>
            <div>
              <strong>{{ chapter.status === 'locked' ? '未解锁章节' : chapter.objective }}</strong>
              <p v-if="chapter.status === 'locked'" class="muted">完成前一章节后解锁</p>
              <p v-else class="muted">{{ chapter.conflict }}</p>
            </div>
            <span class="archive-chapter-status">{{ chapter.status === 'completed' ? '已完成' : chapter.status === 'current' ? '当前章节' : '未解锁' }}</span>
          </li>
        </ol>
      </section>

      <section v-show="activeTab === 'endings'" id="archive-panel-endings" class="drawer-section archive-panel" role="tabpanel" tabindex="0" aria-labelledby="archive-tab-endings">
        <h3>结局图鉴</h3>
        <p class="archive-progress">已达成 {{ achievedEndingCount }} / {{ endingRows.length }} 个结局</p>
        <div v-if="endingRows.length" class="archive-ending-list">
          <article v-for="ending in endingRows" :key="ending.id" class="archive-ending" :class="{ achieved: ending.achieved }">
            <template v-if="ending.achieved">
              <span class="cat-pill">{{ ending.category }}</span>
              <strong>{{ ending.title }}</strong>
              <p>{{ ending.summary }}</p>
              <span class="gallery-state">已达成</span>
            </template>
            <template v-else>
              <span class="cat-pill">待探索</span>
              <strong class="ending-mystery">???</strong>
              <p class="muted">完成更多选择后解锁这个结局。</p>
            </template>
          </article>
        </div>
        <p v-else class="muted archive-empty">当前故事还没有可记录的结局。</p>
      </section>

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

