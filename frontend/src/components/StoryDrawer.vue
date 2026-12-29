<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, watch } from "vue";

import type { ReachedEnding, StoryBlueprint, StoryState } from "@/types";
import { buildChronicle } from "@/utils/chronicle";

const props = defineProps<{
  open: boolean;
  blueprint: StoryBlueprint;
  storyState: StoryState;
  reachedEnding: ReachedEnding | null;
}>();
const emit = defineEmits<{ (event: "close"): void }>();

const chronicle = computed(() => buildChronicle(props.storyState.recent_state_changes, props.blueprint));
const currentEpisode = computed(() => {
  const active = props.storyState.episodes.find((episode) => episode.status === "in_progress");
  return props.blueprint.episodes.find((episode) => episode.number === (active?.number ?? 1)) ?? props.blueprint.episodes[0];
});
const unlockedIds = computed(() => new Set((props.storyState.unlocked_character_cards ?? []).map((card) => card.id)));

function onKeydown(event: KeyboardEvent): void {
  if (event.key === "Escape" && props.open) emit("close");
}

watch(() => props.open, (open) => {
  if (typeof document === "undefined") return;
  document.body.style.overflow = open ? "hidden" : "";
});

onMounted(() => document.addEventListener("keydown", onKeydown));
onBeforeUnmount(() => {
  document.removeEventListener("keydown", onKeydown);
  if (typeof document !== "undefined") document.body.style.overflow = "";
});
</script>

<template>
  <div v-if="open" class="drawer-layer" role="presentation" @click.self="emit('close')">
    <aside class="story-drawer" aria-label="剧本抽屉">
      <header class="drawer-head">
        <div>
          <span class="eyebrow">剧本</span>
          <h2>{{ blueprint.title }}</h2>
        </div>
        <button class="ghost" type="button" aria-label="关闭剧本抽屉" @click="emit('close')">×</button>
      </header>

      <section class="drawer-section">
        <p class="drawer-logline">{{ blueprint.logline }}</p>
        <p v-if="reachedEnding || storyState.status === 'completed'" class="drawer-status">本剧已完结</p>
        <template v-else-if="currentEpisode">
          <p><b>第 {{ currentEpisode.number }} 集目标</b><br />{{ currentEpisode.objective }}</p>
          <p><b>当前冲突</b><br />{{ currentEpisode.conflict }}</p>
        </template>
      </section>

      <section class="drawer-section">
        <h3>人物档案</h3>
        <div v-if="blueprint.characters?.length" class="drawer-characters">
          <article v-for="character in blueprint.characters" :key="character.id" class="drawer-character">
            <div class="drawer-character-name">
              <strong>{{ character.name }}</strong>
              <span v-if="unlockedIds.has(character.id)" class="unlock-mark">🔓 底牌已揭晓</span>
            </div>
            <span class="muted">{{ character.role }}</span>
            <p>{{ character.goal }}</p>
            <div class="tag-row"><span v-for="tag in character.personality" :key="tag" class="tag">{{ tag }}</span></div>
          </article>
        </div>
        <p v-else class="muted">人物档案将在蓝图提供后显示。</p>
      </section>

      <section class="drawer-section">
        <h3>本局选择编年史</h3>
        <ol v-if="chronicle.length" class="chronicle-list">
          <li v-for="entry in chronicle" :key="`${entry.sequence}-${entry.choiceText}`">
            <span class="chronicle-episode">第 {{ entry.episodeNumber ?? "?" }} 集</span>
            <strong>{{ entry.choiceText }}</strong>
            <span v-if="entry.metricDeltas.length" class="delta-row">
              <span v-for="delta in entry.metricDeltas" :key="delta.metricId" :class="delta.delta >= 0 ? 'delta-up' : 'delta-down'">
                {{ delta.name }} {{ delta.label }}
              </span>
            </span>
          </li>
        </ol>
        <p v-else class="muted">作出第一个选择后，这里会记录你的剧情轨迹。</p>
      </section>
    </aside>
  </div>
</template>
