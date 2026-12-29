<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from "vue";

import EndingCard from "@/components/EndingCard.vue";
import { useStoryStore } from "@/stores/story";
import { splitNarrationSegments } from "@/utils/narrationFormat";

const store = useStoryStore();
const narrationBox = ref<HTMLElement | null>(null);

const EPISODE_STATUS_LABELS: Record<string, string> = {
  completed: "已完成",
  in_progress: "进行中",
  planned: "待展开",
};

const episode = computed(() => store.currentEpisode);
const completedEpisodes = computed(
  () => store.storyState?.episodes.filter((item) => item.status === "completed").length ?? 0,
);
const atmosphereClass = computed(() => {
  if (metrics.value.some((metric) => metric.value <= 20)) return "atmosphere-tense";
  if (metrics.value.some((metric) => metric.value >= 80)) return "atmosphere-radiant";
  return "";
});
const narrationSegments = computed(() => splitNarrationSegments(store.narration?.text ?? ""));
const metrics = computed(() => {
  const story = store.blueprint;
  const storyState = store.storyState;
  if (!story || !storyState) return [];
  return storyState.metrics.map((metricState) => {
    const blueprint = story.metrics.find((metric) => metric.id === metricState.metric_id);
    const clamped = Math.max(0, Math.min(100, metricState.current_value));
    return {
      key: metricState.metric_id,
      name: blueprint?.name ?? metricState.metric_id,
      value: metricState.current_value,
      barWidth: `${clamped}%`,
      low: blueprint?.low_label ?? metricState.metric_id,
      high: blueprint?.high_label ?? "",
    };
  });
});

function episodeStatusText(status: string): string {
  return EPISODE_STATUS_LABELS[status] ?? status;
}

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
  if (Number.isFinite(saved) && saved > 0) {
    window.scrollTo({ top: saved });
  } else {
    window.scrollTo({ top: 0 });
  }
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

watch(
  () => store.publicId,
  () => {
    requestAnimationFrame(restorePosition);
  },
);

// 选了选项之后把视线带到新旁白，而不是停在按钮上（新一回合的正文在该处）。
watch(
  () => store.narration?.sequence,
  (sequence, previous) => {
    if (sequence === undefined || previous === undefined || sequence === previous) return;
    requestAnimationFrame(() =>
      narrationBox.value?.scrollIntoView({ behavior: "smooth", block: "start" }),
    );
  },
);
</script>

<template>
  <section class="panel" :class="atmosphereClass">
    <h2 class="story-title">{{ store.blueprint?.title }}</h2>
    <div class="muted story-meta">
      {{ store.blueprint?.genre }} · {{ store.blueprint?.theme }} —— {{ store.blueprint?.logline }}
    </div>

    <div class="metrics">
      <div v-for="metric in metrics" :key="metric.key" class="metric">
        <div class="metric-head">
          <span class="metric-name">{{ metric.name }}</span>
          <span class="v">{{ metric.value }}</span>
        </div>
        <div class="k">{{ metric.low }} → {{ metric.high }}</div>
        <div class="bar"><i :style="{ width: metric.barWidth }"></i></div>
      </div>
    </div>

    <div class="episodes">
      <span
        v-for="item in store.storyState?.episodes ?? []"
        :key="item.number"
        class="ep"
        :class="item.status"
      >
        第 {{ item.number }} 集 · {{ episodeStatusText(item.status) }}
      </span>
    </div>

    <div v-if="episode && !store.reachedEnding && !store.finished" class="objective">
      <div class="label">第 {{ episode.number }} 集目标</div>
      <div class="objective-text">{{ episode.objective }}</div>
      <div class="label label-gap">当前冲突</div>
      <div class="objective-text">{{ episode.conflict }}</div>
    </div>
  </section>

  <section v-if="store.needsNarration" class="panel narration-action">
    <p class="muted">当前回合还没有旁白，可以在需要时生成一次。</p>
    <button
      class="primary"
      type="button"
      :disabled="store.playing || store.narrating"
      @click="store.narrate(store.storyState?.last_sequence ?? 0)"
    >
      生成本回合旁白（调用一次模型）
    </button>
  </section>

  <section v-if="store.narrating || store.narration" ref="narrationBox">
    <div v-if="store.narrating" class="panel muted">旁白生成中…（这一步才调用模型）</div>
    <div v-else-if="store.narration" class="narration">
      <div class="meta">旁白 · 回合锚点 {{ store.narration.sequence }} · {{ store.narration.model }}</div>
      <div class="narration-body">
        <template v-for="(segment, index) in narrationSegments" :key="`${segment.kind}-${index}`">
          <span v-if="segment.kind === 'dialogue'" class="dialogue-quote">{{ segment.text }}</span>
          <span v-else>{{ segment.text }}</span>
        </template>
      </div>
    </div>
  </section>

  <EndingCard
    v-if="store.reachedEnding"
    :ending="store.reachedEnding"
    :completed-episodes="completedEpisodes"
    :endings="store.blueprint?.endings ?? []"
    :metrics="metrics"
    :story-title="store.blueprint?.title ?? ''"
    :genre="store.blueprint?.genre ?? ''"
    :unlocked-character-cards="store.storyState?.unlocked_character_cards ?? null"
    @back="store.backToList()"
    @again="store.backToList('create')"
  />

  <section v-else-if="store.finished" class="panel">
    <h2>故事已完结</h2>
    <p class="muted">这个存档的所有集数已经结束，可以返回列表重温或创作新故事。</p>
    <button class="primary" type="button" @click="store.backToList()">返回列表</button>
  </section>

  <section v-else class="choices" aria-label="本集选项">
    <button
      v-for="choice in episode?.choices ?? []"
      :key="choice.id"
      class="choice"
      type="button"
      :disabled="store.playing || store.narrating"
      @click="store.play(choice.id)"
    >
      <span class="choice-text">{{ choice.text }}</span>
      <small>{{ choice.consequence_hint || choice.intent }}</small>
    </button>
    <div v-if="store.playing" class="muted">推进中…（规则算数，不进模型）</div>
  </section>
</template>
