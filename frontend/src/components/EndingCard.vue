<script setup lang="ts">
import { computed, ref, watch } from "vue";

import { api } from "@/api";
import CharacterAvatar from "@/components/CharacterAvatar.vue";
import type { CheckStoryPlanData, ClueProgress, CollectedClue, EndingBlueprint, PathStep, ReachedEnding, StoryBlueprint, UnlockedCharacterCard } from "@/types";
import { exportEndingPoster } from "@/utils/endingPoster";
import { buildEndingShareText, buildStoryShareUrl, copyShareUrl, copyText } from "@/utils/shareLink";

const props = defineProps<{
  ending: ReachedEnding;
  completedEpisodes: number;
  endings: EndingBlueprint[];
  metrics: { name: string; value: number }[];
  storyTitle: string;
  genre: string;
  blueprint?: StoryBlueprint | null;
  publicId: string;
  collectedClues?: CollectedClue[] | null;
  clueProgress?: ClueProgress | null;
  unlockedCharacterCards?: UnlockedCharacterCard[] | null;
  episodeCount?: number;
  forking?: boolean;
}>();

const emit = defineEmits<{
  (event: "back"): void;
  (event: "again"): void;
  (event: "sequel"): void;
  (event: "fork", fromEpisode: number): void;
}>();

const CATEGORY_LABELS: Record<string, string> = {
  low: "低线结局",
  high: "高线结局",
  mixed: "混合结局",
};

const categoryText = computed(
  () => CATEGORY_LABELS[props.ending.category] ?? props.ending.category,
);
const unlockedCount = computed(
  () => props.endings.filter((item) => item.id === props.ending.ending_key).length,
);
const characterCardsOpen = ref(false);
const posterStatus = ref("");
const shareStatus = ref("");
const selectedForkEpisode = ref(1);
const routeOpen = ref(false);
const routeLoading = ref(false);
const routeError = ref("");
const routeResult = ref<CheckStoryPlanData | null>(null);
const forkEpisodes = computed(() => {
  const count = props.episodeCount ?? props.completedEpisodes;
  return Array.from({ length: Math.max(0, count - 1) }, (_, index) => index + 2);
});

watch(
  () => props.episodeCount,
  (count) => {
    const fallback = Math.max(1, (count ?? props.completedEpisodes) - 1);
    selectedForkEpisode.value = forkEpisodes.value.includes(fallback) ? fallback : (forkEpisodes.value[0] ?? 1);
  },
  { immediate: true },
);

function directionText(category: string): string {
  if (category === "high") return "高线走向待探索";
  if (category === "low") return "低线走向待探索";
  return "混合走向待探索";
}

function requestFork(fromEpisode: number): void {
  emit("fork", fromEpisode);
}

function formatPath(path: PathStep[]): string {
  return path.map((step) => `第 ${step.episode_number} 集：${step.choice_text}`).join(" → ");
}

async function toggleHiddenRoutes(): Promise<void> {
  routeOpen.value = !routeOpen.value;
  if (!routeOpen.value || routeResult.value || !props.blueprint) return;
  routeLoading.value = true;
  routeError.value = "";
  try {
    routeResult.value = await api.checkStory(props.publicId);
  } catch (error) {
    routeError.value = error instanceof Error ? error.message : "路线体检暂时失败，请稍后重试。";
  } finally {
    routeLoading.value = false;
  }
}

function isAchieved(item: EndingBlueprint): boolean {
  return item.id === props.ending.ending_key;
}

function endingForRoute(endingId: string): EndingBlueprint | null {
  return props.endings.find((item) => item.id === endingId) ?? null;
}

function routeIsAchieved(endingId: string): boolean {
  return endingId === props.ending.ending_key;
}
const clueCount = computed(() => props.clueProgress ?? (props.collectedClues?.length ? { collected: props.collectedClues.length, total: props.collectedClues.length } : null));

async function savePoster(): Promise<void> {
  posterStatus.value = await exportEndingPoster({
    storyTitle: props.storyTitle,
    genre: props.genre,
    endingCategory: props.ending.category,
    endingTitle: props.ending.title,
    endingSummary: props.ending.summary,
    metrics: props.metrics,
    completedEpisodes: props.completedEpisodes,
    clueProgress: props.clueProgress,
  });
}
async function copyStoryShare(): Promise<void> {
  shareStatus.value = await copyShareUrl(buildStoryShareUrl(props.publicId));
}
async function copyAchievement(): Promise<void> { shareStatus.value = await copyText(buildEndingShareText({ storyTitle: props.storyTitle, endingTitle: props.ending.title, endingCategory: categoryText.value, completedEpisodes: props.completedEpisodes, publicId: props.publicId, clueProgress: clueCount.value }), "战绩已复制"); }

watch(
  () => [props.publicId, props.ending.ending_key, props.unlockedCharacterCards, props.blueprint],
  () => {
    characterCardsOpen.value = false;
    posterStatus.value = "";
    shareStatus.value = "";
    routeOpen.value = false;
    routeResult.value = null;
    routeError.value = "";
  },
);
</script>

<template>
  <section class="panel ending-panel" aria-label="结局卡片">
    <h2>已达成结局</h2>
    <div class="ending">
      <div class="ending-badge">
        <span class="cat-pill">{{ categoryText }}</span>
        <span class="ending-key">{{ ending.ending_key }}</span>
      </div>
      <h3>{{ ending.title }}</h3>
      <p class="ending-summary">{{ ending.summary }}</p>
      <p v-if="completedEpisodes > 0" class="muted ending-seq">
        共完成 {{ completedEpisodes }} 集 · 已达成结局
      </p>
      <p v-if="clueCount" class="muted clue-progress">线索回收 {{ clueCount.collected }} / {{ clueCount.total }}</p>
      <div class="ending-gallery" aria-label="本剧结局图鉴">
        <h4>本剧结局图鉴（已解锁 {{ unlockedCount }} / {{ endings.length }}）</h4>
        <div class="ending-gallery-grid">
          <article v-for="item in endings" :key="item.id" class="ending-gallery-card" :class="{ achieved: isAchieved(item) }">
            <template v-if="isAchieved(item)">
              <span class="cat-pill">{{ CATEGORY_LABELS[item.category] ?? item.category }}</span>
              <strong>{{ item.title }}</strong>
              <span class="gallery-state">已达成</span>
            </template>
            <template v-else>
              <span class="cat-pill">{{ CATEGORY_LABELS[item.category] ?? item.category }}</span>
              <strong class="ending-mystery">???</strong>
              <span class="gallery-state">{{ directionText(item.category) }}</span>
            </template>
          </article>
        </div>
      </div>
      <section v-if="blueprint" class="hidden-route-section" aria-label="隐藏结局路线">
        <button class="ghost reveal-button" type="button" :aria-expanded="routeOpen" @click="toggleHiddenRoutes">
          🧭 查看隐藏结局最短路线
        </button>
        <p v-if="routeError" class="checker-error" role="status">{{ routeError }}</p>
        <div v-if="routeOpen && routeLoading" class="muted route-loading">路线体检中…</div>
        <div v-if="routeOpen && routeResult" class="hidden-route-list">
          <article v-for="route in routeResult.reachable_endings" :key="route.ending_id" class="hidden-route-card">
            <div class="hidden-route-head">
              <strong>{{ endingForRoute(route.ending_id)?.title ?? route.ending_id }}</strong>
              <span>{{ routeIsAchieved(route.ending_id) ? "已达成" : "待探索" }}</span>
            </div>
            <p class="muted">命中 {{ Math.round(route.hit_rate * 100) }}% · {{ route.hit_count }} 次</p>
            <p class="route-path">{{ formatPath(route.sample_path) }}</p>
            <button v-if="!routeIsAchieved(route.ending_id) && forkEpisodes.includes(2)" class="ghost fork-route-button" type="button" :disabled="forking" @click="requestFork(2)">
              从第 2 集分叉试这条线
            </button>
          </article>
          <p v-if="!routeResult.reachable_endings.length" class="muted">没有可展示的可达结局路线。</p>
        </div>
      </section>
      <div v-if="unlockedCharacterCards && unlockedCharacterCards.length > 0" class="character-cards">
        <button
          class="ghost reveal-button"
          type="button"
          :aria-expanded="characterCardsOpen"
          @click="characterCardsOpen = !characterCardsOpen"
        >
          🔓 掀开角色底牌
        </button>
        <div v-if="characterCardsOpen" class="character-card-list">
          <article v-for="card in unlockedCharacterCards" :key="card.id" class="character-card">
            <CharacterAvatar :id="card.id" :name="card.name" size="sm" />
            <h4>{{ card.name }}</h4>
            <p><b>角色</b>{{ card.role }}</p>
            <p><b>目标</b>{{ card.goal }}</p>
            <p><b>隐情</b>{{ card.hidden_truth }}</p>
          </article>
        </div>
      </div>
      <div class="ending-actions">
        <button class="ghost" type="button" @click="emit('back')">返回主菜单</button>
        <button class="primary" type="button" @click="emit('again')">再写一个故事</button>
        <button class="ghost" type="button" @click="emit('sequel')">同题材再拍</button>
        <button class="ghost poster-button" type="button" @click="savePoster">保存结局海报</button>
        <button class="ghost share-button" type="button" @click="copyStoryShare">复制分享链接</button>
        <button class="ghost share-button" type="button" @click="copyAchievement">复制战绩</button>
      </div>
      <div v-if="forkEpisodes.length" class="fork-replay">
        <label for="fork-episode">平行宇宙起点</label>
        <select id="fork-episode" v-model.number="selectedForkEpisode" :disabled="forking">
          <option v-for="number in forkEpisodes" :key="number" :value="number">第 {{ number }} 集</option>
        </select>
        <button class="ghost fork-button" type="button" :disabled="forking" @click="requestFork(selectedForkEpisode)">
          {{ forking ? "正在开启平行宇宙…" : `⏳ 从第 ${selectedForkEpisode} 集分叉重玩` }}
        </button>
      </div>
      <p v-if="posterStatus" class="muted poster-status" role="status">{{ posterStatus }}</p>
      <p v-if="shareStatus" class="muted share-status" role="status">{{ shareStatus }}</p>
    </div>
  </section>
</template>
