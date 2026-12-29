<script setup lang="ts">
import { computed, ref, watch } from "vue";

import type { EndingBlueprint, ReachedEnding, UnlockedCharacterCard } from "@/types";
import { exportEndingPoster } from "@/utils/endingPoster";

const props = defineProps<{
  ending: ReachedEnding;
  completedEpisodes: number;
  endings: EndingBlueprint[];
  metrics: { name: string; value: number }[];
  storyTitle: string;
  genre: string;
  unlockedCharacterCards?: UnlockedCharacterCard[] | null;
}>();

const emit = defineEmits<{
  (event: "back"): void;
  (event: "again"): void;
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

function directionText(category: string): string {
  if (category === "high") return "高线走向待探索";
  if (category === "low") return "低线走向待探索";
  return "混合走向待探索";
}

function isAchieved(item: EndingBlueprint): boolean {
  return item.id === props.ending.ending_key;
}

async function savePoster(): Promise<void> {
  posterStatus.value = await exportEndingPoster({
    storyTitle: props.storyTitle,
    genre: props.genre,
    endingCategory: props.ending.category,
    endingTitle: props.ending.title,
    endingSummary: props.ending.summary,
    metrics: props.metrics,
    completedEpisodes: props.completedEpisodes,
  });
}

watch(
  () => [props.ending.ending_key, props.unlockedCharacterCards],
  () => {
    characterCardsOpen.value = false;
    posterStatus.value = "";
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
            <h4>{{ card.name }}</h4>
            <p><b>角色</b>{{ card.role }}</p>
            <p><b>目标</b>{{ card.goal }}</p>
            <p><b>隐情</b>{{ card.hidden_truth }}</p>
          </article>
        </div>
      </div>
      <div class="ending-actions">
        <button class="ghost" type="button" @click="emit('back')">返回列表</button>
        <button class="primary" type="button" @click="emit('again')">再写一个故事</button>
        <button class="ghost poster-button" type="button" @click="savePoster">保存结局海报</button>
      </div>
      <p v-if="posterStatus" class="muted poster-status" role="status">{{ posterStatus }}</p>
    </div>
  </section>
</template>
