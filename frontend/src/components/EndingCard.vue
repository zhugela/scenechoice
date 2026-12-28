<script setup lang="ts">
import { computed } from "vue";

import type { EndingBlueprint } from "@/types";

defineProps<{ ending: EndingBlueprint; endingSequence: number | null }>();
const emit = defineEmits<{ (event: "again"): void }>();

const categoryLabel = computed(() => ({ low: "低线结局", high: "高线结局", mixed: "混合结局" }));

defineExpose({ categoryLabel });
</script>

<template>
  <section class="panel">
    <h2>结局卡片</h2>
    <div class="ending">
      <div class="cat">{{ categoryLabel[ending.category] }} · {{ ending.id }}</div>
      <h3>{{ ending.title }}</h3>
      <p>{{ ending.summary }}</p>
      <p v-if="endingSequence" class="muted">你在回合 {{ endingSequence }} 走到了这一步。</p>
      <button class="primary" @click="emit('again')">再写一个故事</button>
    </div>
  </section>
</template>
