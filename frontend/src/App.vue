<script setup lang="ts">
import { onMounted, ref, watch } from "vue";

import CreateView from "@/components/CreateView.vue";
import ApiKeyDialog from "@/components/ApiKeyDialog.vue";
import PlayerView from "@/components/PlayerView.vue";
import { readStoryIdFromHash, useStoryStore } from "@/stores/story";
import { readLaunchTarget, syncStoryUrl } from "@/utils/shareLink";
import { getActiveApiKey } from "@/utils/apiKeyStorage";
import { readSoundEnabled, saveSoundEnabled } from "@/utils/soundCue";

const store = useStoryStore();
type Theme = "dark" | "light";
const FONT_STEPS = [15, 17, 20];
const savedTheme = localStorage.getItem("sc-theme");
const theme = ref<Theme>(savedTheme === "light" ? "light" : "dark");
const rawStep = Number(localStorage.getItem("sc-font-step") ?? "1");
const fontStep = ref(Number.isInteger(rawStep) && rawStep >= 0 && rawStep < FONT_STEPS.length ? rawStep : 1);
const hasApiKey = ref(Boolean(getActiveApiKey()));
const apiKeyDialogOpen = ref(false);
const soundEnabled = ref(readSoundEnabled());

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
function openApiKeyDialog() {
  apiKeyDialogOpen.value = true;
}
function onApiKeySaved(apiKey: string) {
  hasApiKey.value = Boolean(apiKey.trim());
}
function toggleSound() {
  soundEnabled.value = !soundEnabled.value;
  saveSoundEnabled(soundEnabled.value);
}
function focusHomeSection(target: "home" | "featured" | "create" | "archive"): void {
  window.requestAnimationFrame(() => {
    document.getElementById(`home-${target}`)?.scrollIntoView({ behavior: "smooth", block: "start" });
  });
}
watch(theme, applyTheme);
watch(fontStep, applyFont);
onMounted(async () => {
  applyTheme();
  applyFont();
  void store.loadStories();
  void store.loadPresets();
  const launch = readLaunchTarget();
  const initialStoryId = launch.storyId ?? readStoryIdFromHash();
  if (initialStoryId) {
    await store.openStory(initialStoryId);
    if (!store.publicId) syncStoryUrl(null);
  } else if (launch.presetId) {
    await store.startPreset(launch.presetId);
    if (!store.publicId) syncStoryUrl(null);
  }
});
</script>

<template>
  <div class="shell">
    <header v-if="!store.publicId" class="topbar">
      <h1>幕择 <span>SCENECHOICE</span></h1>
      <button class="ghost topbar-btn key-entry" type="button" title="设置 DeepSeek Key" @click="openApiKeyDialog">Key<span v-if="hasApiKey" class="key-dot" aria-label="已填写"></span></button>
      <button class="ghost topbar-btn" type="button" title="字号" aria-label="循环字号" @click="cycleFont">Aa{{ fontStep === 0 ? "" : "+".repeat(fontStep) }}</button>
      <button class="ghost topbar-btn" type="button" :title="theme === 'dark' ? '切换日间模式' : '切换暗夜模式'" @click="toggleTheme">
        {{ theme === "dark" ? "☀" : "☾" }}
      </button>
      <button class="ghost topbar-btn sound-entry" type="button" :aria-label="soundEnabled ? '关闭音效' : '开启音效'" :aria-pressed="soundEnabled" @click="toggleSound">{{ soundEnabled ? "🔊" : "🔇" }}</button>
    </header>
    <nav v-if="!store.publicId" class="desktop-home-nav" aria-label="首页导航">
      <button type="button" @click="focusHomeSection('home')">Home</button>
      <button type="button" @click="focusHomeSection('featured')">精选剧目</button>
      <button type="button" @click="focusHomeSection('create')">创作</button>
      <button type="button" @click="focusHomeSection('archive')">存档</button>
    </nav>

    <div v-if="store.error" class="error" role="alert">
      <span class="error-text">{{ store.error }}</span>
      <button v-if="store.errorNeedsApiKey" class="ghost retry-btn" type="button" @click="openApiKeyDialog">填写我的 DeepSeek Key</button>
      <button v-if="store.lastFailedAction" class="ghost retry-btn" type="button" @click="store.retryLastFailure()">重试</button>
    </div>
    <div v-if="store.opening" class="panel muted">正在读取存档…</div>
    <PlayerView
      v-if="store.publicId && store.blueprint && store.storyState"
      :theme="theme"
      :font-step="fontStep"
      :has-api-key="hasApiKey"
      :sound-enabled="soundEnabled"
      @toggle-theme="toggleTheme"
      @cycle-font="cycleFont"
      @open-api-key="openApiKeyDialog"
      @toggle-sound="toggleSound"
    />
    <CreateView v-else />
    <ApiKeyDialog :open="apiKeyDialogOpen" :has-api-key="hasApiKey" @close="apiKeyDialogOpen = false" @saved="onApiKeySaved" />
  </div>
</template>
