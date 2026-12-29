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
const fontStep = ref<number>(
  Number.isInteger(rawStep) && rawStep >= 0 && rawStep < FONT_STEPS.length ? rawStep : 1,
);

function applyTheme() {
  document.documentElement.dataset.theme = theme.value;
  localStorage.setItem("sc-theme", theme.value);
  const meta = document.querySelector('meta[name="theme-color"]');
  if (meta) {
    meta.setAttribute("content", theme.value === "light" ? "#f5f3ee" : "#0f1115");
  }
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
  const initialStoryId = readStoryIdFromHash();
  if (initialStoryId) {
    void store.openStory(initialStoryId);
  }
});
</script>

<template>
  <div class="shell">
    <header class="topbar">
      <button
        v-if="store.publicId"
        class="ghost topbar-btn"
        type="button"
        title="回到列表"
        @click="store.backToList()"
      >
        ← 列表
      </button>
      <h1>幕择 SceneChoice</h1>
      <button
        class="ghost topbar-btn"
        type="button"
        title="字号"
        @click="cycleFont()"
      >
        A{{ fontStep === 0 ? "" : "+".repeat(fontStep) }}
      </button>
      <button
        class="ghost topbar-btn"
        type="button"
        title="日夜模式"
        @click="toggleTheme()"
      >
        {{ theme === "dark" ? "☀" : "☾" }}
      </button>
    </header>

    <div v-if="store.error" class="error" role="alert">
      <span class="error-text">{{ store.error }}</span>
      <button
        v-if="store.lastFailedAction"
        class="ghost retry-btn"
        type="button"
        @click="store.retryLastFailure()"
      >
        重试
      </button>
    </div>

    <div v-if="store.opening" class="panel muted">正在读取存档…</div>

    <PlayerView v-if="store.publicId && store.blueprint && store.storyState" />
    <CreateView v-else />
  </div>
</template>
