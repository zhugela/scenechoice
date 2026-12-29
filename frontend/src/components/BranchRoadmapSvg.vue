<script setup lang="ts">
import { computed } from "vue";

import type { CheckStoryPlanData, EndingBlueprint } from "@/types";

const props = withDefaults(defineProps<{
  result: CheckStoryPlanData;
  endings?: EndingBlueprint[];
  spoilerSafe?: boolean;
}>(), { endings: () => [], spoilerSafe: false });

const rows = computed(() => [
  ...props.result.reachable_endings.map((item) => ({ id: item.ending_id, kind: "reachable", path: item.sample_path, rate: item.hit_rate })),
  ...props.result.unreachable_ending_ids.map((id) => ({ id, kind: "unreachable", path: [], rate: 0 })),
  ...(props.result.dead_end_count > 0 ? [{ id: "dead-end", kind: "dead", path: props.result.dead_end_samples[0]?.sample_path ?? [], rate: 0 }] : []),
]);
function labelFor(id: string, index: number, kind: string): string {
  if (props.spoilerSafe) return kind === "dead" ? "死路" : `结局 ${index + 1}（待解锁）`;
  if (kind === "dead") return "死路";
  return props.endings?.find((ending) => ending.id === id)?.title ?? id;
}
function choiceLabel(text: string): string {
  return props.spoilerSafe ? "选择" : text;
}
</script>

<template>
  <div class="roadmap-wrap" aria-label="分支结局路线图">
    <svg class="branch-roadmap" viewBox="0 0 760 280" role="img" aria-label="分支结局路线图">
      <g v-for="episode in Math.max(1, result.reachable_endings[0]?.sample_path.length ?? 1)" :key="`episode-${episode}`">
        <circle :cx="80 + (episode - 1) * 150" cy="54" r="18" class="roadmap-episode" />
        <text :x="80 + (episode - 1) * 150" y="58" text-anchor="middle">第 {{ episode }} 集</text>
        <line v-if="episode > 1" :x1="80 + (episode - 2) * 150 + 18" y1="54" :x2="80 + (episode - 1) * 150 - 18" y2="54" class="roadmap-link" />
      </g>
      <g v-for="(row, index) in rows" :key="`${row.kind}-${row.id}-${index}`">
        <line :x1="80 + Math.max(0, (row.path.length - 1) * 150)" y1="72" :x2="600" :y2="100 + index * 48" class="roadmap-link" />
        <circle cx="620" :cy="100 + index * 48" r="14" :class="`roadmap-ending roadmap-${row.kind}`" />
        <text x="642" :y="104 + index * 48">{{ labelFor(row.id, index, row.kind) }}</text>
        <text v-if="row.kind === 'reachable'" x="642" :y="119 + index * 48" class="roadmap-rate">{{ Math.round(row.rate * 100) }}%</text>
        <text v-if="row.path.length" :x="80 + Math.min(3, row.path.length) * 150" :y="93 + index * 48" class="roadmap-choice">{{ choiceLabel(row.path[row.path.length - 1].choice_text) }}</text>
      </g>
    </svg>
  </div>
</template>
