<script setup lang="ts">
import { computed } from "vue";

const props = withDefaults(defineProps<{ id: string; name: string; size?: "sm" | "md" }>(), { size: "md" });
const palettes = [
  ["#75e6c1", "#173c3a"],
  ["#9dccff", "#1d3152"],
  ["#f5c98a", "#4b3021"],
  ["#e7a5c6", "#49253e"],
];
const hash = computed(() => [...props.id].reduce((total, char) => total + char.charCodeAt(0), 0));
const palette = computed(() => palettes[hash.value % palettes.length]);
const initial = computed(() => props.name.trim().slice(0, 1) || "剧");
const dimension = computed(() => props.size === "sm" ? 34 : 48);
</script>

<template>
  <span class="character-avatar" :class="`avatar-${size}`" :style="{ '--avatar-accent': palette[0], '--avatar-bg': palette[1] }" :aria-label="`${name}头像`">
    <svg :width="dimension" :height="dimension" viewBox="0 0 48 48" role="img" aria-hidden="true">
      <circle cx="24" cy="24" r="22" fill="var(--avatar-bg)" stroke="var(--avatar-accent)" stroke-width="1.5" />
      <path d="M8 32 18 22l6 5 8-12 8 9" fill="none" stroke="var(--avatar-accent)" stroke-width="1.5" opacity=".7" />
      <circle cx="36" cy="13" r="3" fill="var(--avatar-accent)" opacity=".8" />
      <text x="24" y="31" text-anchor="middle" fill="var(--avatar-accent)" font-size="17" font-weight="700">{{ initial }}</text>
    </svg>
  </span>
</template>
