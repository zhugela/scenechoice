<script setup lang="ts">
import { onMounted, ref, watch } from "vue";

import CreateView from "@/components/CreateView.vue";
import PlayerView from "@/components/PlayerView.vue";
import { useStoryStore } from "@/stores/story";

const store = useStoryStore();

type Theme = "dark" | "light";
const FONT_STEPS = [15, 17, 20];

const theme = ref<Theme>((localStorage.getItem("sc-theme") as Theme) || "dark");
const fontStep = ref<number>(Number(localStorage.getItem("sc-font-step") ?? 1));

function applyTheme() {
  document.documentElement.dataset.theme = theme.value;
  localStorage.setItem("sc-theme", theme.value);
}

function applyFont() {
  const size = FONT_STEPS[fontStep.value] ?? 17;
  document.documentElement.style.setProperty("--reading-size", `${size}px`);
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
});
</script>

<template>
  <div class="shell">
    <header class="topbar">
      <button v-if="store.publicId" class="ghost" title="回到列表" @click="store.backToList()">← 列表</button>
      <h1>幕择 SceneChoice</h1>
      <button class="ghost" title="字号" @click="cycleFont()">A{{ fontStep === 0 ? "" : "+".repeat(fontStep) }}</button>
      <button class="ghost" title="日夜模式" @click="toggleTheme()">{{ theme === "dark" ? "☀" : "☾" }}</button>
    </header>

    <div v-if="store.error" class="error" role="alert">
      <span>{{ store.error }}</span>
      <button
        v-if="store.lastFailedAction"
        class="ghost"
        @click="store.retryLastFailure()"
      >
        重试
      </button>
    </div>

    <PlayerView v-if="store.publicId && store.blueprint" />
    <CreateView v-else />
  </div>
</template>
