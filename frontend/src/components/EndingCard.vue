<script setup lang="ts">
import { computed } from "vue";

import type { ReachedEnding } from "@/types";

const props = defineProps<{
  ending: ReachedEnding;
  completedEpisodes: number;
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
      <div class="ending-actions">
        <button class="ghost" type="button" @click="emit('back')">返回列表</button>
        <button class="primary" type="button" @click="emit('again')">再写一个故事</button>
      </div>
    </div>
  </section>
</template>
