<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from "vue";

import EndingCard from "@/components/EndingCard.vue";
import StoryDrawer from "@/components/StoryDrawer.vue";
import { useStoryStore } from "@/stores/story";
import { latestChoiceEcho } from "@/utils/chronicle";
import { splitNarrationSegments } from "@/utils/narrationFormat";

const store = useStoryStore();
const narrationBox = ref<HTMLElement | null>(null);
const drawerOpen = ref(false);
type Theme = "dark" | "light";
const playerTheme = ref<Theme>(localStorage.getItem("sc-theme") === "light" ? "light" : "dark");
const savedFontStep = Number(localStorage.getItem("sc-font-step") ?? "1");
const playerFontStep = ref(Number.isInteger(savedFontStep) && savedFontStep >= 0 && savedFontStep < 3 ? savedFontStep : 1);

function togglePlayerTheme(): void {
  playerTheme.value = playerTheme.value === "dark" ? "light" : "dark";
  document.documentElement.dataset.theme = playerTheme.value;
  localStorage.setItem("sc-theme", playerTheme.value);
  document.querySelector('meta[name="theme-color"]')?.setAttribute("content", playerTheme.value === "light" ? "#f5f3ee" : "#0a0c10");
}

function cyclePlayerFont(): void {
  playerFontStep.value = (playerFontStep.value + 1) % 3;
  document.documentElement.style.setProperty("--reading-size", `${[15, 17, 20][playerFontStep.value] ?? 17}px`);
  localStorage.setItem("sc-font-step", String(playerFontStep.value));
}

const episode = computed(() => store.currentEpisode);
const completedEpisodes = computed(
  () => store.storyState?.episodes.filter((item) => item.status === "completed").length ?? 0,
);
const metrics = computed(() => {
  const story = store.blueprint;
  const storyState = store.storyState;
  if (!story || !storyState) return [];
  return storyState.metrics.map((metricState) => {
    const definition = story.metrics.find((metric) => metric.id === metricState.metric_id);
    const clamped = Math.max(0, Math.min(100, metricState.current_value));
    return {
      key: metricState.metric_id,
      name: definition?.name ?? metricState.metric_id,
      value: metricState.current_value,
      barWidth: `${clamped}%`,
      low: definition?.low_label ?? "低",
      high: definition?.high_label ?? "高",
    };
  });
});
const atmosphereClass = computed(() => {
  if (metrics.value.some((metric) => metric.value <= 20)) return "atmosphere-tense";
  if (metrics.value.some((metric) => metric.value >= 80)) return "atmosphere-radiant";
  return "";
});
const narrationSegments = computed(() => splitNarrationSegments(store.narration?.text ?? ""));
const choiceEcho = computed(() => latestChoiceEcho(store.storyState?.recent_state_changes, store.blueprint));
const episodeProgress = computed(() => {
  const total = store.blueprint?.episode_count ?? store.storyState?.episodes.length ?? 0;
  const current = episode.value?.number ?? completedEpisodes.value + 1;
  return { current, total };
});

const positionKey = computed(() => (store.publicId ? `sc-pos-${store.publicId}` : ""));
let saveTimer: number | undefined;

function savePosition() {
  if (!positionKey.value) return;
  localStorage.setItem(positionKey.value, String(window.scrollY));
}
function onScroll() {
  window.clearTimeout(saveTimer);
  saveTimer = window.setTimeout(savePosition, 200);
}
function restorePosition() {
  if (!positionKey.value) return;
  const saved = Number(localStorage.getItem(positionKey.value) ?? "0");
  window.scrollTo({ top: Number.isFinite(saved) && saved > 0 ? saved : 0 });
}

onMounted(() => {
  window.addEventListener("scroll", onScroll, { passive: true });
  restorePosition();
});
onBeforeUnmount(() => {
  window.clearTimeout(saveTimer);
  window.removeEventListener("scroll", onScroll);
  savePosition();
});
watch(() => store.publicId, () => {
  drawerOpen.value = false;
  requestAnimationFrame(restorePosition);
});
watch(() => store.narration?.sequence, (sequence, previous) => {
  if (sequence === undefined || previous === undefined || sequence === previous) return;
  requestAnimationFrame(() => narrationBox.value?.scrollIntoView({ behavior: "smooth", block: "start" }));
});
</script>

<template>
  <section class="player-view" :class="atmosphereClass">
    <header class="play-topbar">
      <button class="ghost play-back" type="button" title="回到列表" @click="store.backToList()">←</button>
      <div class="play-heading">
        <strong>{{ store.blueprint?.title }}</strong>
        <span>第 {{ episodeProgress.current }} / {{ episodeProgress.total }} 集</span>
      </div>
      <button class="ghost drawer-trigger" type="button" title="打开剧本抽屉" @click="drawerOpen = true">剧本</button>
      <button class="ghost drawer-trigger" type="button" title="字号" aria-label="循环字号" @click="cyclePlayerFont">Aa{{ playerFontStep === 0 ? "" : "+".repeat(playerFontStep) }}</button>
      <button class="ghost drawer-trigger" type="button" :title="playerTheme === 'dark' ? '切换日间模式' : '切换暗夜模式'" @click="togglePlayerTheme">{{ playerTheme === "dark" ? "☀" : "☾" }}</button>
    </header>

    <div class="progress-thread" aria-label="当前指标">
      <div v-for="metric in metrics" :key="metric.key" class="thread-metric">
        <div class="thread-label"><span>{{ metric.name }}</span><b>{{ metric.value }}</b></div>
        <div class="thread-line"><i :style="{ width: metric.barWidth }"></i></div>
      </div>
    </div>

    <main class="reading-stage">
      <div class="stage-meta">{{ store.blueprint?.genre }} · {{ store.blueprint?.theme }}</div>
      <p class="stage-logline">{{ store.blueprint?.logline }}</p>

      <div v-if="episode && !store.reachedEnding && !store.finished" class="objective-strip">
        第 {{ episode.number }} 集 · {{ episode.objective }}
      </div>

      <div v-if="choiceEcho" class="choice-echo">
        上一幕选择回显 · 第 {{ choiceEcho.episodeNumber ?? "?" }} 集：{{ choiceEcho.choiceText }}
      </div>

      <section v-if="store.narrating || store.narration" ref="narrationBox" class="narration-wrap">
        <div v-if="store.narrating" class="narration-loading">旁白生成中…（这一步才调用模型）</div>
        <article v-else-if="store.narration" class="narration">
          <div class="meta">旁白 · 回合锚点 {{ store.narration.sequence }}</div>
          <div class="narration-body">
            <template v-for="(segment, index) in narrationSegments" :key="`${segment.kind}-${index}`">
              <span v-if="segment.kind === 'dialogue'" class="dialogue-quote">{{ segment.text }}</span>
              <span v-else>{{ segment.text }}</span>
            </template>
          </div>
        </article>
      </section>

      <section v-if="store.needsNarration" class="narration-action">
        <p class="muted">当前回合还没有旁白，可以在需要时生成一次。</p>
        <button class="primary" type="button" :disabled="store.playing || store.narrating" @click="store.narrate(store.storyState?.last_sequence ?? 0)">
          生成本回合旁白（调用一次模型）
        </button>
      </section>

      <EndingCard
        v-if="store.reachedEnding"
        :ending="store.reachedEnding"
        :completed-episodes="completedEpisodes"
        :endings="store.blueprint?.endings ?? []"
        :metrics="metrics"
        :story-title="store.blueprint?.title ?? ''"
        :genre="store.blueprint?.genre ?? ''"
        :episode-count="store.blueprint?.episode_count ?? completedEpisodes"
        :forking="store.forking"
        :unlocked-character-cards="store.storyState?.unlocked_character_cards ?? null"
        @back="store.backToList()"
        @again="store.backToList('create')"
        @fork="store.forkFromEpisode($event)"
      />

      <section v-else-if="store.finished" class="ending-panel">
        <h2>故事已完结</h2>
        <p class="muted">这个存档的所有集数已经结束，可以返回列表重温或创作新故事。</p>
        <button class="primary" type="button" @click="store.backToList()">返回列表</button>
      </section>

      <section v-else class="choices" aria-label="本集选项">
        <button v-for="choice in episode?.choices ?? []" :key="choice.id" class="choice" type="button" :disabled="store.playing || store.narrating" @click="store.play(choice.id)">
          <span class="choice-text">{{ choice.text }}</span>
          <small>{{ choice.consequence_hint || choice.intent }}</small>
        </button>
        <div v-if="store.playing" class="muted">推进中…（规则算数，不进模型）</div>
      </section>
    </main>

    <StoryDrawer
      v-if="store.blueprint && store.storyState"
      :open="drawerOpen"
      :blueprint="store.blueprint"
      :story-state="store.storyState"
      :reached-ending="store.reachedEnding"
      @close="drawerOpen = false"
    />
  </section>
</template>
