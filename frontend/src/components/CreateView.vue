<script setup lang="ts">
import { computed, nextTick, onMounted, ref } from "vue";

import BlueprintCheckerDialog from "@/components/BlueprintCheckerDialog.vue";
import { useStoryStore } from "@/stores/story";
import { buildPresetShareUrl, copyShareUrl } from "@/utils/shareLink";

const store = useStoryStore();
const inspiration = ref("");
const episodeCount = ref<3 | 5>(3);
const listPanel = ref<HTMLElement | null>(null);
const inspirationInput = ref<HTMLTextAreaElement | null>(null);
const busy = computed(() => store.creating || store.opening || store.startingPresetId !== null);
const checkerOpen = ref(false);
const presetShareStatus = ref<Record<string, string>>({});
const activePresetIndex = ref(0);
const discoverQuery = ref("");
const savesQuery = ref("");
const archiveFilter = ref<"all" | "in_progress" | "completed" | "starred">("all");
const savesSort = ref<"recent" | "title">("recent");
const starred = ref<Set<string>>(new Set());
const continuingStoryId = ref<string | null>(null);
function saveStarred(): void { try { localStorage.setItem("sc-starred-items", JSON.stringify([...starred.value])); } catch { /* storage unavailable */ } }
function toggleStar(id: string): void { const next = new Set(starred.value); next.has(id) ? next.delete(id) : next.add(id); starred.value = next; saveStarred(); }
const activePreset = computed(() => store.presets[activePresetIndex.value] ?? store.presets[0]);
const normalizedDiscoverQuery = computed(() => discoverQuery.value.trim().toLowerCase());
const normalizedSavesQuery = computed(() => savesQuery.value.trim().toLowerCase());
const filteredPresets = computed(() => store.presets.filter((preset) => {
  const query = normalizedDiscoverQuery.value;
  return !query || [preset.title, preset.genre, preset.logline, preset.tagline].some((value) => value.toLowerCase().includes(query));
}));
function storyUpdatedAt(value: string | null | undefined): number | null {
  if (typeof value !== "string" || value.trim() === "") return null;
  const timestamp = Date.parse(value);
  return Number.isFinite(timestamp) ? timestamp : null;
}
function orderStoriesByUpdatedAt(stories: typeof store.stories): typeof store.stories {
  const dated = stories.map((story, index) => ({ story, index, timestamp: storyUpdatedAt(story.updated_at) }));
  if (dated.some((entry) => entry.timestamp === null)) return stories;
  return dated
    .sort((left, right) => (right.timestamp! - left.timestamp!) || (left.index - right.index))
    .map((entry) => entry.story);
}
const storyTitleCollator = new Intl.Collator("zh-CN", { numeric: true, sensitivity: "base" });
function orderStoriesByTitle(stories: typeof store.stories): typeof store.stories {
  return stories
    .map((story, index) => ({ story, index }))
    .sort((left, right) => storyTitleCollator.compare(left.story.title, right.story.title) || (left.index - right.index))
    .map((entry) => entry.story);
}
function storyUpdatedAtLabel(value: string | null | undefined): string {
  const timestamp = storyUpdatedAt(value);
  if (timestamp === null) return "最近更新时间未知";
  const formatted = new Intl.DateTimeFormat("zh-CN", {
    year: "numeric",
    month: "numeric",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  }).format(timestamp);
  return `最近更新 ${formatted}`;
}
const orderedStories = computed(() => orderStoriesByUpdatedAt(store.stories));
const sortedStories = computed(() => savesSort.value === "title" ? orderStoriesByTitle(store.stories) : orderedStories.value);
const filteredStories = computed(() => sortedStories.value.filter((story) => {
  const query = normalizedSavesQuery.value;
  const matchesQuery = !query || [story.title, story.genre, story.logline].some((value) => value.toLowerCase().includes(query));
  const matchesStatus = archiveFilter.value === "all" || (archiveFilter.value === "starred" ? starred.value.has(`story:${story.public_id}`) : story.status === archiveFilter.value);
  return matchesQuery && matchesStatus;
}));
const latestInProgressStory = computed(() => orderedStories.value.find((story) => story.status === "in_progress") ?? null);
const hasSaveFilters = computed(() => Boolean(normalizedSavesQuery.value) || archiveFilter.value !== "all");
function cyclePreset(step: number): void {
  if (!store.presets.length) return;
  activePresetIndex.value = (activePresetIndex.value + step + store.presets.length) % store.presets.length;
}
function selectPreset(index: number): void { activePresetIndex.value = index; }
const presetFallbacks: Record<string, { mood: string; accent: string }> = {
  midnight_echo: { mood: "暗夜回声", accent: "#75e6c1" },
  promotion_eve: { mood: "悬疑压迫", accent: "#f5c98a" },
  last_subway: { mood: "冷光末班", accent: "#9dccff" },
};
function presetMood(preset: { id: string; mood?: string }): string {
  return preset.mood ?? presetFallbacks[preset.id]?.mood ?? "幕间悬念";
}
function presetStyle(preset: { id: string; accent_color?: string }): Record<string, string> {
  const accent = /^#[0-9a-f]{6}$/i.test(preset.accent_color ?? "")
    ? preset.accent_color!
    : presetFallbacks[preset.id]?.accent ?? "#75e6c1";
  return { "--preset-accent": accent, "--preset-glow": `${accent}44` };
}
async function copyPresetShare(presetId: string): Promise<void> {
  presetShareStatus.value = { ...presetShareStatus.value, [presetId]: await copyShareUrl(buildPresetShareUrl(presetId)) };
}
const inspirationTemplates = ["悬疑 · 暴雨孤岛", "职场 · 晋升前夜", "科幻 · 末班循环", "都市 · 遗产博弈"];
const inspirationCopies = ["暴雨封锁孤岛，唯一的求救信号却来自已经失踪三天的自己。", "晋升名单公布前夜，我发现老板的秘密竟写着我的名字。", "末班列车每次抵达同一站，我却是车上唯一记得上一圈的人。", "继承遗产的条件是找出家族里最想让我消失的人。"];
function applyInspiration(index: number): void { if (busy.value) return; inspiration.value = inspirationCopies[index]; inspirationInput.value?.focus(); }
async function focusCreate(): Promise<void> {
  await nextTick();
  document.getElementById("home-create")?.scrollIntoView({ behavior: "smooth", block: "start" });
  inspirationInput.value?.focus();
}
async function retryPresets(): Promise<void> {
  if (busy.value || store.loadingPresets) return;
  await store.loadPresets();
}
async function retryStories(): Promise<void> {
  if (busy.value || store.loadingList) return;
  await store.loadStories();
}
async function continueLatestStory(): Promise<void> {
  const story = latestInProgressStory.value;
  if (!story || busy.value || continuingStoryId.value !== null) return;
  continuingStoryId.value = story.public_id;
  try {
    await store.openStory(story.public_id);
  } finally {
    if (continuingStoryId.value === story.public_id) continuingStoryId.value = null;
  }
}
function storyProgressText(status: string, episodeCount: number): string {
  if (status === "completed") return `${episodeCount}/${episodeCount} 集 · 已完结`;
  if (status === "in_progress") return `进行中 · ${episodeCount} 集短剧`;
  return "尚未开演";
}
function coverLabel(value: string): string {
  return value.trim().slice(0, 2).toUpperCase() || "SC";
}
async function submit() {
  const text = inspiration.value.trim();
  if (text.length < 5) {
    store.lastFailedAction = null;
    store.error = "灵感至少 5 个字。";
    return;
  }
  await store.createStory(text, episodeCount.value);
}
onMounted(async () => {
  try { const saved = JSON.parse(localStorage.getItem("sc-starred-items") ?? "[]"); if (Array.isArray(saved)) starred.value = new Set(saved.filter((item): item is string => typeof item === "string")); } catch { starred.value = new Set(); }
  const focus = store.homeFocus;
  const draft = store.draftInspiration;
  store.draftInspiration = null;
  store.homeFocus = null;
  if (draft) inspiration.value = draft;
  if (!focus) { if (draft) await nextTick(); else return; }
  await nextTick();
  requestAnimationFrame(() => {
    if (focus === "create" || draft) {
      window.scrollTo({ top: 0 });
      inspirationInput.value?.focus();
    } else {
      listPanel.value?.scrollIntoView({ behavior: "smooth", block: "start" });
    }
  });
});
</script>

<template>
  <main class="home-view">
    <section id="home-home" class="home-hero">
      <div class="brand-kicker">幕择 · SCENECHOICE</div>
      <h2>写一句灵感，演完一部互动短剧。</h2>
      <p>规则决定走向与结局，AI 只负责把这一幕写活。</p>
    </section>

    <section v-if="latestInProgressStory" class="continue-save" aria-label="继续游玩">
      <div class="continue-save-copy">
        <span class="eyebrow">CONTINUE</span>
        <h3>{{ latestInProgressStory.title }}</h3>
        <p class="continue-save-genre">{{ latestInProgressStory.genre }} · 你的故事</p>
        <p class="continue-save-progress">{{ storyProgressText(latestInProgressStory.status, latestInProgressStory.episode_count) }}</p>
        <p class="continue-save-updated">{{ storyUpdatedAtLabel(latestInProgressStory.updated_at) }}</p>
      </div>
      <button
        class="primary continue-save-button"
        type="button"
        :disabled="busy || continuingStoryId !== null"
        @click="continueLatestStory"
        @keydown.enter.prevent="continueLatestStory"
      >{{ continuingStoryId !== null ? "正在读取…" : "继续游玩 →" }}</button>
    </section>

    <section id="home-featured" class="preset-section content-flow" aria-label="精选剧目">
      <div class="preset-heading">
        <div><span class="eyebrow">DISCOVER</span><h3>精选剧目</h3></div>
        <span class="result-count" aria-live="polite">{{ filteredPresets.length }} 部可开演剧目</span>
      </div>
      <div class="scope-tools discover-tools">
        <label class="sr-only" for="discover-search">搜索精选剧目</label>
        <input id="discover-search" v-model="discoverQuery" type="search" aria-label="搜索精选剧目" placeholder="搜索剧名、类型或简介" />
      </div>
      <div v-if="store.loadingPresets" class="content-rail content-skeleton-rail" aria-busy="true" aria-label="正在加载精选剧目">
        <article v-for="slot in 3" :key="`preset-skeleton-${slot}`" class="content-skeleton preset-skeleton" aria-hidden="true">
          <span class="skeleton-cover"></span><span class="skeleton-line skeleton-line-wide"></span><span class="skeleton-line"></span><span class="skeleton-line skeleton-line-short"></span>
        </article>
      </div>
      <div v-else-if="store.presetLoadFailed" class="catalog-load-failure" role="status">
        <p class="muted">精选剧目暂时不可用，可以继续写下你的灵感。</p>
        <button class="ghost retry-btn" type="button" :disabled="busy" @click="retryPresets">重试加载精选剧目</button>
      </div>
      <div v-else-if="store.presets.length === 0" class="empty-state empty-discover">
        <p class="muted">暂时没有可开演剧目，可以继续写下你的灵感。</p>
        <button class="ghost" type="button" :disabled="busy" @click="focusCreate">写下第一句灵感</button>
      </div>
      <p v-else-if="filteredPresets.length === 0" class="muted empty-discover">没有匹配的精选剧目，试试其他关键词。</p>
      <div v-else class="preset-grid content-rail">
        <article
          v-for="preset in filteredPresets"
          :key="preset.id"
          class="preset-card"
          :style="presetStyle(preset)"
          role="button"
          tabindex="0"
          :aria-disabled="busy"
          @click="!busy && store.startPreset(preset.id)"
          @keydown.enter.prevent="!busy && store.startPreset(preset.id)"
          @keydown.space.prevent="!busy && store.startPreset(preset.id)"
        >
          <div class="content-cover" aria-hidden="true"><span>{{ coverLabel(preset.genre) }}</span><i></i></div>
          <button class="star-button" type="button" :aria-pressed="starred.has(`preset:${preset.id}`)" :aria-label="starred.has(`preset:${preset.id}`) ? '取消收藏' : '收藏剧目'" @click.stop="toggleStar(`preset:${preset.id}`)" @keydown.stop>{{ starred.has(`preset:${preset.id}`) ? "★" : "☆" }}</button>
          <small>{{ preset.genre }} · SceneChoice Originals</small>
          <span class="preset-mood">{{ presetMood(preset) }}</span>
          <strong>{{ preset.title }}</strong>
          <p class="content-summary">{{ preset.tagline || preset.logline }}</p>
          <div class="content-meta"><span>免等待</span><span>{{ preset.episode_count }} 集</span></div>
          <button class="preset-play content-play" type="button" :disabled="busy" @click.stop="store.startPreset(preset.id)" @keydown.stop>{{ store.startingPresetId === preset.id ? "正在入戏…" : "开始演出 →" }}</button>
          <button class="ghost preset-share-button" type="button" :disabled="busy" @click.stop="copyPresetShare(preset.id)" @keydown.stop>复制分享链接</button>
          <span v-if="presetShareStatus[preset.id]" class="muted preset-share-status" role="status">{{ presetShareStatus[preset.id] }}</span>
        </article>
      </div>
    </section>
    <section id="home-create" class="inspiration-card">
      <label for="inspiration">你的灵感</label>
      <textarea id="inspiration" ref="inspirationInput" v-model="inspiration" maxlength="500" placeholder="一句灵感，例如：新人主播误开麦后被恶意剪辑" :disabled="busy" />
      <div class="inspiration-capsules" aria-label="灵感模板">
        <button v-for="(template, index) in inspirationTemplates" :key="template" class="inspiration-capsule" type="button" :disabled="busy" @click="applyInspiration(index)">{{ template }}</button>
      </div>
      <div class="create-bar">
        <div class="episode-switch" role="group" aria-label="剧集长度">
          <button type="button" :class="{ selected: episodeCount === 3 }" :disabled="busy" @click="episodeCount = 3">3 集短剧</button>
          <button type="button" :class="{ selected: episodeCount === 5 }" :disabled="busy" @click="episodeCount = 5">5 集长剧</button>
        </div>
        <button class="shoot-button" type="button" :disabled="busy" @click="submit()">{{ store.creating ? "生成中…" : "开拍 →" }}</button>
      </div>
      <p class="muted model-note">一句话写自己的剧（约 15 秒生成专属剧本，消耗一次模型）</p>
      <ol v-if="store.creating || store.stages.some((stage) => stage.state !== 'pending')" class="stages">
        <li v-for="stage in store.stages" :key="stage.key" :class="stage.state"><span>{{ stage.state === "done" ? "✓" : stage.state === "active" ? "…" : "·" }}</span><span>{{ stage.label }}</span></li>
      </ol>
    </section>

    <section v-if="store.presets.length > 0 && activePreset" class="featured-hero" :style="presetStyle(activePreset)" aria-label="主推剧目">
      <div class="featured-copy">
        <span class="eyebrow">今晚主推 · {{ activePreset.genre }}</span>
        <span class="preset-mood">{{ presetMood(activePreset) }}</span>
        <h3>{{ activePreset.title }}</h3>
        <p class="featured-tagline">{{ activePreset.tagline }}</p>
        <p class="featured-logline">{{ activePreset.logline }}</p>
        <div class="featured-actions">
          <button class="primary" type="button" :disabled="busy" @click="store.startPreset(activePreset.id)">{{ store.startingPresetId === activePreset.id ? "正在入戏…" : "立即开演 →" }}</button>
          <button class="ghost" type="button" :disabled="busy" @click="copyPresetShare(activePreset.id)">复制分享链接</button>
        </div>
      </div>
      <div class="featured-controls">
        <button class="carousel-arrow" type="button" aria-label="上一部主推剧" :disabled="busy" @click="cyclePreset(-1)">←</button>
        <div class="carousel-dots" role="tablist" aria-label="主推剧目切换">
          <button v-for="(preset, index) in store.presets" :key="preset.id" type="button" :class="{ selected: index === activePresetIndex }" :aria-label="`切换到${preset.title}`" @click="selectPreset(index)" />
        </div>
        <button class="carousel-arrow" type="button" aria-label="下一部主推剧" :disabled="busy" @click="cyclePreset(1)">→</button>
      </div>
    </section>
    <button class="ghost blueprint-checker-entry" type="button" @click="checkerOpen = true">蓝图体检</button>

    <section id="home-archive" ref="listPanel" class="archive-section content-flow">
      <div class="archive-heading"><div><span class="eyebrow">SAVES</span><h3>继续你的故事</h3></div><span class="result-count" aria-live="polite">{{ filteredStories.length }} 部存档</span></div>
      <div class="scope-tools archive-tools" aria-label="存档搜索与筛选">
        <label class="sr-only" for="saves-search">搜索存档</label>
        <input id="saves-search" v-model="savesQuery" type="search" aria-label="搜索存档" placeholder="搜索存档剧名、类型或简介" />
        <div class="status-filters" role="group" aria-label="存档状态筛选">
          <button type="button" :class="{ selected: archiveFilter === 'all' }" @click="archiveFilter = 'all'">全部</button>
          <button type="button" :class="{ selected: archiveFilter === 'in_progress' }" @click="archiveFilter = 'in_progress'">进行中</button>
          <button type="button" :class="{ selected: archiveFilter === 'completed' }" @click="archiveFilter = 'completed'">已通关</button>
          <button type="button" :class="{ selected: archiveFilter === 'starred' }" @click="archiveFilter = 'starred'">收藏</button>
        </div>
        <div class="save-sort" role="group" aria-label="存档排序">
          <span class="save-sort-label">排序</span>
          <button type="button" :class="{ selected: savesSort === 'recent' }" :aria-pressed="savesSort === 'recent'" @click="savesSort = 'recent'">最近更新</button>
          <button type="button" :class="{ selected: savesSort === 'title' }" :aria-pressed="savesSort === 'title'" @click="savesSort = 'title'">标题</button>
        </div>
      </div>
      <div v-if="store.loadingList" class="content-rail content-skeleton-rail" aria-busy="true" aria-label="正在加载存档">
        <article v-for="slot in 2" :key="`save-skeleton-${slot}`" class="content-skeleton save-skeleton" aria-hidden="true">
          <span class="skeleton-cover"></span><span class="skeleton-line skeleton-line-wide"></span><span class="skeleton-line"></span><span class="skeleton-line skeleton-line-short"></span>
        </article>
      </div>
      <div v-else-if="store.listLoadFailed" class="catalog-load-failure" role="status">
        <p class="muted">存档暂时无法加载，请稍后重试。</p>
        <button class="ghost retry-btn" type="button" :disabled="busy" @click="retryStories">重试加载存档</button>
      </div>
      <div v-else-if="store.stories.length === 0" class="empty-state empty-archive">
        <p class="muted">还没有存档，先写下第一句灵感吧。</p>
        <button class="ghost" type="button" :disabled="busy" @click="focusCreate">开始新故事</button>
      </div>
      <div v-else-if="filteredStories.length === 0" class="muted empty-archive">{{ hasSaveFilters ? "没有符合当前筛选的存档，试试其他条件。" : "暂时没有可显示的存档。" }}</div>
      <div v-else class="story-list content-rail">
        <div v-for="story in filteredStories" :key="story.public_id" class="story-item save-card" role="button" tabindex="0" :aria-disabled="busy" @click="!busy && store.openStory(story.public_id)" @keydown.enter.prevent="!busy && store.openStory(story.public_id)" @keydown.space.prevent="!busy && store.openStory(story.public_id)">
          <div class="content-cover save-cover" aria-hidden="true"><span>{{ coverLabel(story.genre) }}</span><i></i></div>
          <button class="star-button" type="button" :aria-pressed="starred.has(`story:${story.public_id}`)" :aria-label="starred.has(`story:${story.public_id}`) ? '取消收藏' : '收藏剧目'" @click.stop="toggleStar(`story:${story.public_id}`)" @keydown.stop>{{ starred.has(`story:${story.public_id}`) ? "★" : "☆" }}</button>
          <span class="story-status-dot" :class="story.status"></span>
          <span class="story-copy"><strong>{{ story.title }}</strong><small>{{ story.genre }} · 你的故事</small><small>{{ storyProgressText(story.status, story.episode_count) }}</small><small class="story-updated">{{ storyUpdatedAtLabel(story.updated_at) }}</small></span>
          <span class="story-arrow">继续 →</span>
        </div>
      </div>
    </section>
  </main>
  <BlueprintCheckerDialog :open="checkerOpen" :current-blueprint="store.blueprint" @close="checkerOpen = false" />
</template>
