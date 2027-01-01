<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from "vue";

import EndingCard from "@/components/EndingCard.vue";
import CharacterAvatar from "@/components/CharacterAvatar.vue";
import EpisodeIntertitle from "@/components/EpisodeIntertitle.vue";
import StoryDrawer from "@/components/StoryDrawer.vue";
import TensionBar from "@/components/TensionBar.vue";
import { useStoryStore } from "@/stores/story";
import type { CollectedClue } from "@/types";
import { buildChronicle, latestChoiceEcho } from "@/utils/chronicle";
import { splitNarrationBeats, splitNarrationDialogueBeats, splitNarrationSegments } from "@/utils/narrationFormat";
import { playSoundCue } from "@/utils/soundCue";

const store = useStoryStore();
const narrationBox = ref<HTMLElement | null>(null);
const showTopButton = ref(false);
const drawerOpen = ref(false);
const drawerTrigger = ref<HTMLButtonElement | null>(null);
const intertitleEpisode = ref<number | null>(null);
const clueToast = ref("");
const freeAction = ref("");
const freeActionMode = ref<"do" | "say" | "story" | "see">("do");
const freeActionStatus = ref("");
const freeActionSubmitting = ref(false);
const freeActionDraftKey = computed(() => (store.publicId ? `sc-free-action-${store.publicId}` : ""));
const railOpen = ref(true);
let freeActionGeneration = 0;
let clueToastTimer: number | undefined;
let knownClueCount = 0;
function clueLabel(clue: CollectedClue): string {
  if (typeof clue === "string") return clue;
  return clue.title || clue.name || clue.text || clue.description || "新线索";
}
function showClueToast(clue: CollectedClue): void {
  clueToast.value = `获得线索 · ${clueLabel(clue)}`;
  if (clueToastTimer !== undefined) window.clearTimeout(clueToastTimer);
  clueToastTimer = window.setTimeout(() => { clueToast.value = ""; }, 3000);
}
function restoreFreeActionDraft(): void {
  const key = freeActionDraftKey.value;
  if (!key) {
    freeAction.value = "";
    return;
  }
  try {
    freeAction.value = window.localStorage.getItem(key) ?? "";
  } catch {
    freeAction.value = "";
  }
}
function saveFreeActionDraft(): void {
  const key = freeActionDraftKey.value;
  if (!key) return;
  try {
    if (freeAction.value) window.localStorage.setItem(key, freeAction.value);
    else window.localStorage.removeItem(key);
  } catch {
    // 存储不可用时仍保留当前输入，不影响提交自由行动。
  }
}
function clearFreeActionDraft(): void {
  const key = freeActionDraftKey.value;
  if (!key) return;
  try { window.localStorage.removeItem(key); } catch { /* ignore storage failures */ }
}
type Theme = "dark" | "light";
type Pace = "normal" | "fast" | "instant";
const props = defineProps<{ theme: Theme; fontStep: number; hasApiKey: boolean; soundEnabled: boolean; pace: Pace }>();
const emit = defineEmits<{
  (event: "toggle-theme"): void;
  (event: "cycle-font"): void;
  (event: "open-api-key"): void;
  (event: "toggle-sound"): void;
  (event: "cycle-pace"): void;
  (event: "return-menu"): void;
  (event: "start-create"): void;
}>();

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
const narrationBeats = computed(() => {
  const beats = splitNarrationDialogueBeats(store.narration?.text ?? "", store.blueprint?.characters ?? []);
  const rawBeats = splitNarrationBeats(store.narration?.text ?? "");
  return beats.length > 0
    ? beats
    : rawBeats.length > 0
      ? rawBeats.map((segments) => ({ segments, speaker: null }))
      : (narrationSegments.value.length > 0 ? [{ segments: narrationSegments.value, speaker: null }] : []);
});
const choiceEcho = computed(() => latestChoiceEcho(store.storyState?.recent_state_changes, store.blueprint));
const chronicle = computed(() => buildChronicle(store.storyState?.recent_state_changes, store.blueprint));
const recapOpen = ref(false);
const episodeProgress = computed(() => {
  const total = store.blueprint?.episode_count ?? store.storyState?.episodes.length ?? 0;
  const current = episode.value?.number ?? completedEpisodes.value + 1;
  return { current, total };
});
const progressSummary = computed(() => {
  const raw = store.storyState?.clue_progress ?? undefined;
  const collectedFallback = store.storyState?.collected_clues?.length ?? 0;
  const collectedCandidate = raw?.collected;
  const totalCandidate = raw?.total;
  const collected = Number.isInteger(collectedCandidate) && (collectedCandidate as number) >= 0 ? collectedCandidate as number : collectedFallback;
  const total = Number.isInteger(totalCandidate) && (totalCandidate as number) >= collected ? totalCandidate as number : collected;
  const status = store.reachedEnding || store.finished ? "本剧已完结" : `正在演出第 ${episodeProgress.value.current} 集`;
  return { collected, total, status };
});

const positionKey = computed(() => (store.publicId ? `sc-pos-${store.publicId}` : ""));
let saveTimer: number | undefined;

function savePosition() {
  if (!positionKey.value) return;
  localStorage.setItem(positionKey.value, String(window.scrollY));
}
function onScroll() {
  showTopButton.value = window.scrollY > 320;
  window.clearTimeout(saveTimer);
  saveTimer = window.setTimeout(savePosition, 200);
}
function scrollToTop(): void { window.scrollTo({ top: 0, behavior: window.matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth" }); }
function restorePosition() {
  if (!positionKey.value) return;
  const saved = Number(localStorage.getItem(positionKey.value) ?? "0");
  window.scrollTo({ top: Number.isFinite(saved) && saved > 0 ? saved : 0 });
}

onMounted(() => {
  knownClueCount = store.storyState?.collected_clues?.length ?? 0;
  restoreFreeActionDraft();
  window.addEventListener("scroll", onScroll, { passive: true });
  window.addEventListener("keydown", onKeydown);
  restorePosition();
  onScroll();
});
onBeforeUnmount(() => {
  freeActionGeneration += 1;
  window.clearTimeout(saveTimer);
  window.removeEventListener("scroll", onScroll);
  window.removeEventListener("keydown", onKeydown);
  savePosition();
  if (clueToastTimer !== undefined) window.clearTimeout(clueToastTimer);
});
watch(() => store.publicId, () => {
  freeActionGeneration += 1;
  recapOpen.value = false;
  drawerOpen.value = false;
  intertitleEpisode.value = null;
  clueToast.value = "";
  freeActionStatus.value = "";
  freeActionSubmitting.value = false;
  knownClueCount = store.storyState?.collected_clues?.length ?? 0;
  restoreFreeActionDraft();
  requestAnimationFrame(restorePosition);
});
watch(freeAction, saveFreeActionDraft);
watch(() => episodeProgress.value.current, () => { recapOpen.value = false; });
watch(() => store.storyState?.collected_clues?.length ?? 0, (count) => {
  if (count > knownClueCount) {
    const clue = store.storyState?.collected_clues?.[count - 1];
    if (clue) showClueToast(clue);
  }
  knownClueCount = count;
});
watch(() => episode.value?.number, (number, previous) => {
  if (number === undefined || previous === undefined || number === previous) return;
  intertitleEpisode.value = number;
  playSoundCue("intertitle", props.soundEnabled);
});
watch(() => store.narration?.sequence, (sequence, previous) => {
  if (sequence === undefined || previous === undefined || sequence === previous) return;
  playSoundCue("scene", props.soundEnabled);
  requestAnimationFrame(() => narrationBox.value?.scrollIntoView({ behavior: "smooth", block: "start" }));
});
watch(() => store.reachedEnding?.ending_key, (ending, previous) => {
  if (ending && ending !== previous) playSoundCue("ending", props.soundEnabled);
});
function submitFreeAction(): void {
  const action = freeAction.value.trim();
  if (!action || freeActionSubmitting.value) return;
  const targetId = store.publicId;
  const generation = ++freeActionGeneration;
  freeActionSubmitting.value = true;
  freeActionStatus.value = "正在生成下一段剧情…";
  void store.submitAction(freeActionMode.value, action).then((ok) => {
    if (generation !== freeActionGeneration || store.publicId !== targetId) return;
    if (ok) {
      clearFreeActionDraft();
      freeAction.value = "";
      freeActionStatus.value = "已推进剧情。";
    } else {
      freeActionStatus.value = store.error ?? "自由行动失败，请重试。";
    }
  }).finally(() => {
    if (generation === freeActionGeneration && store.publicId === targetId) {
      freeActionSubmitting.value = false;
    }
  });
}
function submitFreeActionOnShortcut(event: KeyboardEvent): void {
  if (event.key !== "Enter" || (!event.ctrlKey && !event.metaKey)) return;
  event.preventDefault();
  submitFreeAction();
}
function choose(choiceKey: string): void {
  playSoundCue("choice", props.soundEnabled);
  void store.play(choiceKey);
}
function returnToMenu(): void {
  store.backToList();
  emit("return-menu");
}
function startCreate(draft: string | null = null): void {
  store.backToList("create", draft);
  emit("start-create");
}
function closeDrawer(): void {
  drawerOpen.value = false;
  requestAnimationFrame(() => drawerTrigger.value?.focus());
}
function onKeydown(event: KeyboardEvent): void {
  const target = event.target as HTMLElement | null;
  if (target && (["INPUT", "TEXTAREA", "SELECT"].includes(target.tagName) || target.isContentEditable)) return;
  if (intertitleEpisode.value !== null && (event.key === " " || event.key === "Enter")) { event.preventDefault(); intertitleEpisode.value = null; return; }
  if (event.key.toLowerCase() === "b" && !event.ctrlKey && !event.metaKey && !event.altKey) {
    if (drawerOpen.value) closeDrawer();
    else drawerOpen.value = true;
    return;
  }
  if (!["1", "2", "3"].includes(event.key) || drawerOpen.value || store.playing || store.narrating || store.reachedEnding || store.finished) return;
  const choice = episode.value?.choices[Number(event.key) - 1];
  if (choice) choose(choice.id);
}
</script>

<template>
  <section class="player-view" :class="atmosphereClass" :style="{ '--beat-delay': props.pace === 'normal' ? '160ms' : props.pace === 'fast' ? '50ms' : '0ms' }">
    <div v-if="clueToast" class="clue-toast" role="status">{{ clueToast }}</div>
    <button v-if="showTopButton" class="back-to-top" type="button" aria-label="回到顶部" @click="scrollToTop">↑</button>
    <header class="play-topbar">
      <button class="ghost play-back" type="button" title="回到主菜单" aria-label="回到主菜单" @click="returnToMenu">←</button>
      <div class="play-heading">
        <strong>{{ store.blueprint?.title }}</strong>
        <span>第 {{ episodeProgress.current }} / {{ episodeProgress.total }} 集</span>
      </div>
      <button ref="drawerTrigger" class="ghost drawer-trigger" type="button" title="打开剧情档案馆" aria-label="打开剧情档案馆" @click="drawerOpen = true">档案馆</button>
      <button class="ghost drawer-trigger rail-toggle" type="button" :aria-expanded="railOpen" aria-controls="episode-rail" @click="railOpen = !railOpen">{{ railOpen ? "收起栏" : "展开栏" }}</button>
      <button class="ghost drawer-trigger key-entry" type="button" title="设置 DeepSeek Key" @click="emit('open-api-key')">Key<span v-if="props.hasApiKey" class="key-dot" aria-label="已填写"></span></button>
      <button class="ghost drawer-trigger" type="button" title="字号" aria-label="循环字号" @click="emit('cycle-font')">Aa{{ props.fontStep === 0 ? "" : "+".repeat(props.fontStep) }}</button>
      <button class="ghost drawer-trigger" type="button" :title="props.theme === 'dark' ? '切换日间模式' : '切换暗夜模式'" @click="emit('toggle-theme')">{{ props.theme === "dark" ? "☀" : "☾" }}</button>
      <button class="ghost drawer-trigger sound-entry" type="button" :aria-label="props.soundEnabled ? '关闭音效' : '开启音效'" :aria-pressed="props.soundEnabled" @click="emit('toggle-sound')">{{ props.soundEnabled ? "🔊" : "🔇" }}</button>
      <button class="ghost drawer-trigger" type="button" title="切换演播节奏" aria-label="切换演播节奏" @click="emit('cycle-pace')">{{ props.pace === "normal" ? "标准" : props.pace === "fast" ? "快进" : "瞬显" }}</button>
    </header>

    <div class="play-workbench">
      <aside id="episode-rail" class="episode-rail" :class="{ 'rail-is-closed': !railOpen }" aria-label="Episodes">
        <span class="eyebrow">Episodes</span><strong class="episode-rail-title">{{ store.blueprint?.title }}</strong>
        <ol class="episode-list"><li v-for="number in episodeProgress.total" :key="number" :class="{ active: number === episodeProgress.current, completed: number < episodeProgress.current }"><span>{{ String(number).padStart(2, "0") }}</span><b>第 {{ number }} 集</b><small>{{ number < episodeProgress.current ? "已完成" : number === episodeProgress.current ? "正在演出" : "未解锁" }}</small></li></ol>
      </aside>

    <main class="reading-stage">
      <div class="progress-thread" aria-label="当前指标">
        <div v-for="metric in metrics" :key="metric.key" class="thread-metric">
          <div class="thread-label"><span>{{ metric.name }}</span><b>{{ metric.value }}</b></div>
          <div class="thread-line"><i :style="{ width: metric.barWidth }"></i></div>
        </div>
      </div>
      <div v-if="episodeProgress.current >= 2 && chronicle.length > 0 && !store.reachedEnding" class="recap-wrap">
        <button class="recap-toggle" type="button" :aria-expanded="recapOpen" @click="recapOpen = !recapOpen">前情提要 · 已历 {{ chronicle.length }} 幕</button>
        <ol v-if="recapOpen" class="recap-list"><li v-for="entry in chronicle" :key="entry.sequence">第 {{ entry.episodeNumber }} 集 · {{ entry.choiceText }}</li></ol>
      </div>
      <EpisodeIntertitle
        v-if="intertitleEpisode !== null"
        :episode-number="intertitleEpisode"
        :title="episode?.objective"
        @skip="intertitleEpisode = null"
      />
      <div v-if="(store.storyState?.status === 'ready' || (store.storyState?.last_sequence ?? 0) === 0) && !store.narration && !store.narrating && !store.reachedEnding && !store.finished" class="opening-prologue">
        <span class="eyebrow">第一幕 · 开场引子</span>
        <h2>{{ store.blueprint?.title }}</h2>
        <p class="opening-atmosphere">{{ store.blueprint?.genre }} · {{ store.blueprint?.theme }}</p>
        <p class="opening-logline">{{ store.blueprint?.logline }}</p>
        <div v-if="store.blueprint?.characters?.length" class="opening-cast" aria-label="出场人物">
          <span v-for="character in store.blueprint.characters.slice(0, 4)" :key="character.id" class="cast-tag">
            <CharacterAvatar :id="character.id" :name="character.name" size="sm" />
            {{ character.name }} · {{ character.role }}
          </span>
        </div>
      </div>

      <div v-if="choiceEcho" class="choice-echo">
        上一幕选择回显 · 第 {{ choiceEcho.episodeNumber ?? "?" }} 集：{{ choiceEcho.choiceText }}
      </div>

      <section v-if="store.narrating || store.narration" ref="narrationBox" class="narration-wrap">
        <div v-if="store.narrating && !store.streamingText" class="narration-skeleton" aria-label="编剧正在执笔"><strong>编剧正在执笔…</strong><i></i><i></i><i></i></div>
        <p v-if="store.streamingText" class="streaming-preview">{{ store.streamingText }}<span v-if="store.streaming" class="stream-cursor" aria-hidden="true"></span></p>
        <article v-else-if="store.narration" class="narration">
          <div class="meta">旁白 · 回合锚点 {{ store.narration.sequence }}</div>
          <div class="narration-body">
            <p v-for="(beat, beatIndex) in narrationBeats" :key="`${store.narration.sequence}-beat-${beatIndex}`" class="narration-beat" :style="{ '--beat-index': beatIndex }">
              <span v-if="beat.speaker" class="dialogue-row">
                <CharacterAvatar :id="beat.speaker.id" :name="beat.speaker.name" size="sm" />
                <span class="dialogue-bubble">
                  <template v-for="(segment, index) in beat.segments" :key="`${segment.kind}-${beatIndex}-${index}`">
                    <span v-if="segment.kind === 'dialogue'" class="dialogue-quote">{{ segment.text }}</span>
                    <span v-else>{{ segment.text }}</span>
                  </template>
                </span>
              </span>
              <template v-else>
                <template v-for="(segment, index) in beat.segments" :key="`${segment.kind}-${beatIndex}-${index}`">
                  <span v-if="segment.kind === 'dialogue'" class="dialogue-quote">{{ segment.text }}</span>
                  <span v-else>{{ segment.text }}</span>
                </template>
              </template>
            </p>
          </div>
        </article>
      </section>

      <section v-if="!store.reachedEnding && !store.finished" class="free-action" aria-labelledby="free-action-title">
        <div class="free-action-heading">
          <div>
            <span class="eyebrow">自由行动</span>
            <h2 id="free-action-title">让角色自己行动</h2>
          </div>
          <span class="muted">草稿自动保存到本设备</span>
        </div>
        <div class="free-action-modes" role="group" aria-label="自由行动类型">
          <button type="button" :disabled="freeActionSubmitting || store.playing || store.narrating" :class="{ active: freeActionMode === 'do' }" :aria-pressed="freeActionMode === 'do'" @click="freeActionMode = 'do'">做什么</button>
          <button type="button" :disabled="freeActionSubmitting || store.playing || store.narrating" :class="{ active: freeActionMode === 'say' }" :aria-pressed="freeActionMode === 'say'" @click="freeActionMode = 'say'">说什么</button>
          <button type="button" :disabled="freeActionSubmitting || store.playing || store.narrating" :class="{ active: freeActionMode === 'story' }" :aria-pressed="freeActionMode === 'story'" @click="freeActionMode = 'story'">故事</button>
          <button type="button" :disabled="freeActionSubmitting || store.playing || store.narrating" :class="{ active: freeActionMode === 'see' }" :aria-pressed="freeActionMode === 'see'" @click="freeActionMode = 'see'">观察</button>
        </div>
        <textarea v-model="freeAction" rows="3" maxlength="500" :placeholder="freeActionMode === 'do' ? '例如：检查桌上的信封，确认是谁留下的。' : freeActionMode === 'say' ? '例如：我知道你在撒谎，请把真相告诉我。' : freeActionMode === 'story' ? '例如：把故事带到雨夜的车站。' : '例如：观察房间，找出不寻常的细节。'" :disabled="freeActionSubmitting || store.playing || store.narrating" aria-label="自由行动内容" @keydown="submitFreeActionOnShortcut"></textarea>
        <p class="free-action-hint muted">普通 Enter 换行，Ctrl/Cmd + Enter 提交</p>
        <div class="free-action-footer">
          <span class="muted">{{ freeAction.length }}/500<span v-if="freeActionStatus"> · {{ freeActionStatus }}</span></span>
          <button class="primary" type="button" :disabled="!freeAction.trim() || freeActionSubmitting || store.playing || store.narrating" @click="submitFreeAction">{{ freeActionSubmitting ? "生成中…" : "提交自由行动" }}</button>
        </div>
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
        :blueprint="store.blueprint"
        :public-id="store.publicId ?? ''"
        :collected-clues="store.storyState?.collected_clues ?? null"
        :clue-progress="store.storyState?.clue_progress ?? null"
        :episode-count="store.blueprint?.episode_count ?? completedEpisodes"
        :forking="store.forking"
        :unlocked-character-cards="store.storyState?.unlocked_character_cards ?? null"
        @back="returnToMenu"
        @again="startCreate()"
        @sequel="startCreate(`《${store.blueprint?.title ?? ''}》续集（${store.blueprint?.genre ?? '都市'}）：真相曝光后的下一夜，新的危机悄然逼近`)"
        @fork="store.forkFromEpisode($event)"
      />

      <section v-else-if="store.finished" class="ending-panel">
        <h2>故事已完结</h2>
        <p class="muted">这个存档的所有集数已经结束，可以返回列表重温或创作新故事。</p>
        <button class="primary" type="button" @click="returnToMenu">返回主菜单</button>
      </section>

      <section v-else class="choices" aria-label="本集选项">
        <TensionBar :active="!store.playing && !store.narrating && (episode?.choices.length ?? 0) > 0" :reset-key="`${episode?.number ?? 0}-${store.storyState?.last_sequence ?? 0}`" />
        <button v-for="choice in episode?.choices ?? []" :key="choice.id" class="choice" type="button" :disabled="store.playing || store.narrating" @click="choose(choice.id)">
          <span class="choice-text"><kbd class="choice-key">{{ Number(episode?.choices.indexOf(choice)) + 1 }}</kbd>{{ choice.text }}</span>
          <small v-if="choice.intent">{{ choice.intent }}</small>
        </button>
        <div v-if="store.playing" class="muted">推进中…（规则算数，不进模型）</div>
      </section>
    </main>

      <aside class="story-info-rail" aria-label="剧集导航"><span class="eyebrow">剧集进度</span><h2>{{ store.blueprint?.genre }}</h2><p>{{ store.blueprint?.theme }}</p><p class="progress-summary-status">{{ progressSummary.status }}</p><div class="progress-summary" aria-label="非剧透进度摘要"><span>集数进度</span><strong>{{ episodeProgress.current }} / {{ episodeProgress.total }}</strong><span>线索收集</span><strong>{{ progressSummary.collected }} / {{ progressSummary.total }}</strong></div><div class="info-divider"></div><span class="eyebrow">本集目标</span><p class="info-objective">{{ episode?.objective ?? "等待下一幕" }}</p><div class="info-divider"></div><span class="eyebrow">登场人物</span><ul class="info-cast"><li v-for="character in store.blueprint?.characters?.slice(0, 4) ?? []" :key="character.id">{{ character.name }}</li></ul></aside>
    </div>

    <StoryDrawer
      v-if="store.blueprint && store.storyState"
      :open="drawerOpen"
      :blueprint="store.blueprint"
      :story-state="store.storyState"
      :reached-ending="store.reachedEnding"
      @close="closeDrawer"
    />
  </section>
</template>
