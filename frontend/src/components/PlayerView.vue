<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from "vue";

import EndingCard from "@/components/EndingCard.vue";
import { useStoryStore } from "@/stores/story";

const store = useStoryStore();
const narrationBox = ref<HTMLElement | null>(null);

const episode = computed(() => store.currentEpisode);
const metrics = computed(() => {
  const story = store.blueprint;
  const storyState = store.storyState;
  if (!story || !storyState) return [];
  return storyState.metrics.map((metricState) => {
    const blueprint = story.metrics.find((metric) => metric.id === metricState.metric_id);
    return {
      key: metricState.metric_id,
      value: metricState.current_value,
      low: blueprint?.low_label ?? metricState.metric_id,
      high: blueprint?.high_label ?? "",
    };
  });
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
  if (Number.isFinite(saved) && saved > 0) window.scrollTo({ top: saved });
}

onMounted(() => {
  window.addEventListener("scroll", onScroll, { passive: true });
  restorePosition();
});

onBeforeUnmount(() => {
  window.removeEventListener("scroll", onScroll);
  savePosition();
});

// 选了选项之后把视线带到新旁白，而不是停在按钮上（新一回合的正文在该处）。
watch(
  () => store.narration?.sequence,
  (sequence) => {
    if (sequence === undefined) return;
    requestAnimationFrame(() => narrationBox.value?.scrollIntoView({ behavior: "smooth", block: "start" }));
  },
);
</script>

<template>
  <section class="panel">
    <h2>{{ store.blueprint?.title }}</h2>
    <div class="muted">{{ store.blueprint?.genre }} · {{ store.blueprint?.theme }} —— {{ store.blueprint?.logline }}</div>

    <div class="metrics" style="margin-top: 12px">
      <div v-for="metric in metrics" :key="metric.key" class="metric">
        <div class="k">{{ metric.low }} → {{ metric.high }}</div>
        <div class="v">{{ metric.value }}</div>
        <div class="bar"><i :style="{ width: `${metric.value}%` }"></i></div>
      </div>
    </div>

    <div class="episodes">
      <span v-for="item in store.storyState?.episodes ?? []" :key="item.number" class="ep" :class="item.status">
        第 {{ item.number }} 集 · {{ item.status }}
      </span>
    </div>

    <div v-if="episode" class="objective">
      <div class="label">第 {{ episode.number }} 集目标</div>
      <div>{{ episode.objective }}</div>
      <div class="label" style="margin-top: 6px">冲突</div>
      <div>{{ episode.conflict }}</div>
    </div>
  </section>

  <section v-if="store.narrating || store.narration" ref="narrationBox">
    <div v-if="store.narrating" class="panel muted">旁白生成中…（这一步才调用模型）</div>
    <div v-else-if="store.narration" class="narration">
      <div class="meta">旁白 · 回合锚点 {{ store.narration.sequence }} · {{ store.narration.model }}</div>
      {{ store.narration.text }}
    </div>
  </section>

  <EndingCard
    v-if="store.finished && store.ending"
    :ending="store.ending"
    :ending-sequence="store.storyState?.last_sequence ?? null"
    @again="store.backToList()"
  />

  <section v-else class="choices">
    <button
      v-for="choice in episode?.choices ?? []"
      :key="choice.id"
      class="choice"
      :disabled="store.playing || store.narrating"
      @click="store.play(choice.id)"
    >
      <span>{{ choice.text }}</span>
      <small>{{ choice.consequence_hint || choice.intent }}</small>
    </button>
    <div v-if="store.playing" class="muted">推进中…（规则算数，不进模型）</div>
  </section>
</template>
