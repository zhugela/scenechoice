<script setup lang="ts">
import { onMounted, ref, watch } from "vue";

import CreateView from "@/components/CreateView.vue";
import PlayerView from "@/components/PlayerView.vue";
import { readStoryIdFromHash, useStoryStore } from "@/stores/story";

const store = useStoryStore();
type Theme = "dark" | "light";
const FONT_STEPS = [15, 17, 20];
const savedTheme = localStorage.getItem("sc-theme");
const theme = ref<Theme>(savedTheme === "light" ? "light" : "dark");
const rawStep = Number(localStorage.getItem("sc-font-step") ?? "1");
const fontStep = ref(Number.isInteger(rawStep) && rawStep >= 0 && rawStep < FONT_STEPS.length ? rawStep : 1);

function applyTheme() {
  document.documentElement.dataset.theme = theme.value;
  localStorage.setItem("sc-theme", theme.value);
  document.querySelector('meta[name="theme-color"]')?.setAttribute("content", theme.value === "light" ? "#f5f3ee" : "#0a0c10");
}
function applyFont() {
  document.documentElement.style.setProperty("--reading-size", `${FONT_STEPS[fontStep.value] ?? 17}px`);
  localStorage.setItem("sc-font-step", String(fontStep.value));
}
function toggleTheme() {
  theme.value = theme.value === "dark" ? "light" : "dark";
}
function cycleFont() {
  fontStep.value = (fontStep.value + 1) % FONT_STEPS.length;
}
watch(theme, applyTheme);
watch(fontStep, applyFont);
onMounted(() => {
  applyTheme();
  applyFont();
  void store.loadStories();
  void store.loadPresets();
  const initialStoryId = readStoryIdFromHash();
  if (initialStoryId) void store.openStory(initialStoryId);
});
</script>

<template>
  <div class="shell">
    <header v-if="!store.publicId" class="topbar">
      <h1>幕择 <span>SCENECHOICE</span></h1>
      <button class="ghost topbar-btn" type="button" title="字号" aria-label="循环字号" @click="cycleFont">Aa{{ fontStep === 0 ? "" : "+".repeat(fontStep) }}</button>
      <button class="ghost topbar-btn" type="button" :title="theme === 'dark' ? '切换日间模式' : '切换暗夜模式'" @click="toggleTheme">
        {{ theme === "dark" ? "☀" : "☾" }}
      </button>
    </header>

    <div v-if="store.error" class="error" role="alert">
      <span class="error-text">{{ store.error }}</span>
      <button v-if="store.lastFailedAction" class="ghost retry-btn" type="button" @click="store.retryLastFailure()">重试</button>
    </div>
    <div v-if="store.opening" class="panel muted">正在读取存档…</div>
    <PlayerView
      v-if="store.publicId && store.blueprint && store.storyState"
      :theme="theme"
      :font-step="fontStep"
      @toggle-theme="toggleTheme"
      @cycle-font="cycleFont"
    />
    <CreateView v-else />
  </div>
</template>
