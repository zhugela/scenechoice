<script setup lang="ts">
import { nextTick, onBeforeUnmount, onMounted, ref, watch } from "vue";

import CreateView from "@/components/CreateView.vue";
import ApiKeyDialog from "@/components/ApiKeyDialog.vue";
import PlayerView from "@/components/PlayerView.vue";
import { readAutosaveStoryId, readStoryIdFromHash, useStoryStore } from "@/stores/story";
import { readLaunchTarget, syncStoryUrl } from "@/utils/shareLink";
import { getActiveApiKey } from "@/utils/apiKeyStorage";
import { readSoundEnabled, saveSoundEnabled } from "@/utils/soundCue";

const store = useStoryStore();
type Screen = "splash" | "menu" | "home" | "play";
const launch = readLaunchTarget();
const initialStoryId = launch.storyId ?? readStoryIdFromHash();
const screen = ref<Screen>(initialStoryId || launch.presetId ? "play" : "home");
type HomeSection = "home" | "featured" | "archive" | "create";
const HOME_NAV_ITEMS: ReadonlyArray<{ id: HomeSection; label: string }> = [
  { id: "home", label: "Home" },
  { id: "featured", label: "Discover" },
  { id: "archive", label: "Saves" },
  { id: "create", label: "Create" },
];
const activeHomeSection = ref<HomeSection>("home");
let homeSectionObserver: IntersectionObserver | null = null;
let homeSectionScrollCleanup: (() => void) | null = null;
let homeSectionSyncFrame = 0;
const menuNotice = ref("");
const continuing = ref(false);
type Theme = "dark" | "light";
const FONT_STEPS = [15, 17, 20];
const savedTheme = localStorage.getItem("sc-theme");
const theme = ref<Theme>(savedTheme === "light" ? "light" : "dark");
const rawStep = Number(localStorage.getItem("sc-font-step") ?? "1");
const fontStep = ref(Number.isInteger(rawStep) && rawStep >= 0 && rawStep < FONT_STEPS.length ? rawStep : 1);
const hasApiKey = ref(Boolean(getActiveApiKey()));
const apiKeyDialogOpen = ref(false);
const soundEnabled = ref(readSoundEnabled());
type Pace = "normal" | "fast" | "instant";
const pace = ref<Pace>((["normal", "fast", "instant"] as Pace[]).includes(localStorage.getItem("sc-pace") as Pace) ? localStorage.getItem("sc-pace") as Pace : "normal");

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
function cyclePace() { const values: Pace[] = ["normal", "fast", "instant"]; pace.value = values[(values.indexOf(pace.value) + 1) % values.length]; localStorage.setItem("sc-pace", pace.value); }
function enterMenu() { screen.value = "menu"; menuNotice.value = ""; }
function startNewGame() { menuNotice.value = ""; store.backToList("create"); screen.value = "home"; }
async function continueGame() {
  if (continuing.value) return;
  const savedId = readAutosaveStoryId();
  if (!savedId) { menuNotice.value = "还没有可继续的存档，先开始一局新故事吧。"; return; }
  menuNotice.value = "";
  continuing.value = true;
  screen.value = "play";
  try {
    await store.openStory(savedId);
    if (!store.publicId) { screen.value = "menu"; menuNotice.value = "最近存档暂时无法打开，请稍后重试。"; }
  } finally {
    continuing.value = false;
  }
}
function handleReturnToMenu() {
  screen.value = "menu";
  menuNotice.value = "";
}
function handleStartCreate() {
  screen.value = "home";
}
function readHomeSectionElements(): Array<{ id: HomeSection; element: HTMLElement }> {
  return HOME_NAV_ITEMS.flatMap(({ id }) => {
    const element = document.getElementById(`home-${id}`);
    return element ? [{ id, element }] : [];
  });
}
function syncActiveHomeSection(): void {
  const sections = readHomeSectionElements();
  if (sections.length === 0) return;
  // Keep the scroll-spy line near the sticky navigation. Short sections can sit
  // above this line after smooth scrolling, so compare section tops directly.
  const anchor = 96;
  let nextSection = sections[0].id;
  let closestDistance = Number.POSITIVE_INFINITY;
  for (const { id, element } of sections) {
    const distance = Math.abs(element.getBoundingClientRect().top - anchor);
    if (distance < closestDistance) {
      closestDistance = distance;
      nextSection = id;
    }
  }
  activeHomeSection.value = nextSection;
}
function queueHomeSectionSync(): void {
  if (homeSectionSyncFrame !== 0) return;
  homeSectionSyncFrame = window.requestAnimationFrame(() => {
    homeSectionSyncFrame = 0;
    if (screen.value === "home") syncActiveHomeSection();
  });
}
function stopHomeSectionTracking(): void {
  homeSectionObserver?.disconnect();
  homeSectionObserver = null;
  homeSectionScrollCleanup?.();
  homeSectionScrollCleanup = null;
  if (homeSectionSyncFrame !== 0) {
    window.cancelAnimationFrame(homeSectionSyncFrame);
    homeSectionSyncFrame = 0;
  }
}
function startHomeSectionTracking(): void {
  stopHomeSectionTracking();
  const sections = readHomeSectionElements();
  if (sections.length === 0) return;
  const onScroll = () => queueHomeSectionSync();
  window.addEventListener("scroll", onScroll, { passive: true });
  homeSectionScrollCleanup = () => window.removeEventListener("scroll", onScroll);
  if (typeof IntersectionObserver === "function") {
    homeSectionObserver = new IntersectionObserver(() => queueHomeSectionSync(), {
      rootMargin: "-20% 0px -55% 0px",
      threshold: [0, 0.01],
    });
    sections.forEach(({ element }) => homeSectionObserver?.observe(element));
  }
  syncActiveHomeSection();
}
function focusHomeSection(target: HomeSection): void {
  if (screen.value !== "home") screen.value = "home";
  activeHomeSection.value = target;
  window.requestAnimationFrame(() => document.getElementById(`home-${target}`)?.scrollIntoView({ behavior: "smooth", block: "start" }));
}
watch(theme, applyTheme);
watch(fontStep, applyFont);
watch(() => store.publicId, (publicId) => {
  if (publicId) screen.value = "play";
  else if (screen.value === "play") screen.value = "menu";
});
watch(screen, async (nextScreen) => {
  if (nextScreen === "home") {
    await nextTick();
    startHomeSectionTracking();
  } else {
    stopHomeSectionTracking();
  }
});
onMounted(async () => {
  applyTheme();
  applyFont();
  void store.loadStories();
  void store.loadPresets();
  await nextTick();
  if (screen.value === "home") startHomeSectionTracking();
  if (initialStoryId) {
    screen.value = "play";
    await store.openStory(initialStoryId);
    if (!store.publicId) syncStoryUrl(null);
  } else if (launch.presetId) {
    screen.value = "play";
    await store.startPreset(launch.presetId);
    if (!store.publicId) syncStoryUrl(null);
  }
});
onBeforeUnmount(stopHomeSectionTracking);
</script>

<template>
  <div class="shell">
    <section v-if="screen === 'splash'" class="start-screen" aria-label="游戏启动页">
      <p class="brand-kicker">幕择 · SCENECHOICE</p>
      <h1>每一次选择，都会留下回声。</h1>
      <p class="muted">一款由你决定走向的互动叙事游戏。</p>
      <button class="primary start-button" type="button" @click="enterMenu">开始游戏</button>
    </section>
    <section v-else-if="screen === 'menu'" class="main-menu" aria-label="主菜单">
      <p class="brand-kicker">幕择 · SCENECHOICE</p>
      <h1>主菜单</h1>
      <div class="menu-actions">
        <button class="primary" type="button" :disabled="continuing" @click="continueGame">{{ continuing ? "正在读取…" : "继续游戏" }}</button>
        <button class="ghost" type="button" @click="startNewGame">新游戏</button>
      </div>
      <p v-if="menuNotice" class="muted menu-notice" role="status">{{ menuNotice }}</p>
    </section>
    <template v-else>
    <header v-if="!store.publicId" class="topbar">
      <h1>幕择 <span>SCENECHOICE</span></h1>
      <button class="ghost topbar-btn key-entry" type="button" title="设置 DeepSeek Key" @click="openApiKeyDialog">Key<span v-if="hasApiKey" class="key-dot" aria-label="已填写"></span></button>
      <button class="ghost topbar-btn" type="button" title="字号" aria-label="循环字号" @click="cycleFont">Aa{{ fontStep === 0 ? "" : "+".repeat(fontStep) }}</button>
      <button class="ghost topbar-btn" type="button" :title="theme === 'dark' ? '切换日间模式' : '切换暗夜模式'" @click="toggleTheme">
        {{ theme === "dark" ? "☀" : "☾" }}
      </button>
      <button class="ghost topbar-btn sound-entry" type="button" :aria-label="soundEnabled ? '关闭音效' : '开启音效'" :aria-pressed="soundEnabled" @click="toggleSound">{{ soundEnabled ? "🔊" : "🔇" }}</button>
    </header>
    <nav v-if="screen === 'home' && !store.publicId" class="desktop-home-nav" aria-label="首页导航">
      <button
        v-for="item in HOME_NAV_ITEMS"
        :key="item.id"
        type="button"
        :class="{ active: activeHomeSection === item.id }"
        :aria-current="activeHomeSection === item.id ? 'page' : undefined"
        :aria-controls="`home-${item.id}`"
        @click="focusHomeSection(item.id)"
      >{{ item.label }}</button>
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
      :pace="pace"
      @toggle-theme="toggleTheme"
      @cycle-font="cycleFont"
      @open-api-key="openApiKeyDialog"
      @toggle-sound="toggleSound"
      @cycle-pace="cyclePace"
      @return-menu="handleReturnToMenu"
      @start-create="handleStartCreate"
    />
    <CreateView v-else-if="screen === 'home'" />
    <ApiKeyDialog :open="apiKeyDialogOpen" :has-api-key="hasApiKey" @close="apiKeyDialogOpen = false" @saved="onApiKeySaved" />
    </template>
  </div>
</template>
