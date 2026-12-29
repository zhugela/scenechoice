<script setup lang="ts">
import { onBeforeUnmount, onMounted, ref, watch } from "vue";

const props = withDefaults(defineProps<{ episodeNumber: number; title?: string }>(), { title: "" });
const emit = defineEmits<{ (event: "skip"): void }>();
let timer: number | undefined;
const reducedMotion = ref(false);

function clearTimer(): void {
  if (timer !== undefined) window.clearTimeout(timer);
  timer = undefined;
}
function startTimer(): void {
  clearTimer();
  timer = window.setTimeout(() => emit("skip"), reducedMotion.value ? 0 : 800);
}
function refreshMotionPreference(): void {
  reducedMotion.value = window.matchMedia?.("(prefers-reduced-motion: reduce)").matches ?? false;
}
watch(() => props.episodeNumber, startTimer);
onMounted(() => {
  refreshMotionPreference();
  startTimer();
});
onBeforeUnmount(clearTimer);
</script>

<template>
  <button class="episode-intertitle" type="button" aria-label="跳过幕卡" @click="emit('skip')">
    <span class="eyebrow">SceneChoice</span>
    <strong>第 {{ episodeNumber }} 集</strong>
    <span v-if="title" class="intertitle-subtitle">{{ title }}</span>
    <i></i>
  </button>
</template>
