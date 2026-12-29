<script setup lang="ts">
import { ref } from "vue";

import { useStoryStore } from "@/stores/story";

const store = useStoryStore();
const inspiration = ref("");
const episodeCount = ref<3 | 5>(3);

const STORY_STATUS_LABELS: Record<string, string> = {
  ready: "待开局",
  in_progress: "进行中",
  completed: "已完结",
  abandoned: "已放弃",
};

function storyStatusText(status: string): string {
  return STORY_STATUS_LABELS[status] ?? status;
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
</script>

<template>
  <section class="panel">
    <h2>新建故事</h2>
    <textarea
      v-model="inspiration"
      maxlength="500"
      placeholder="一句灵感，例如：新人主播误开麦后被恶意剪辑"
      :disabled="store.creating || store.opening"
    />
    <div class="create-actions">
      <select
        v-model.number="episodeCount"
        class="episode-select"
        aria-label="集数选择"
        :disabled="store.creating || store.opening"
      >
        <option :value="3">3 集</option>
        <option :value="5">5 集</option>
      </select>
      <button
        class="primary"
        type="button"
        :disabled="store.creating || store.opening"
        @click="submit()"
      >
        {{ store.creating ? "生成中…" : "生成故事（调用一次模型）" }}
      </button>
    </div>

    <ol v-if="store.creating || store.stages.some((stage) => stage.state !== 'pending')" class="stages">
      <li v-for="stage in store.stages" :key="stage.key" :class="stage.state">
        <span>{{ stage.state === "done" ? "✓" : stage.state === "active" ? "…" : "·" }}</span>
        <span>{{ stage.label }}</span>
      </li>
    </ol>
  </section>

  <section class="panel">
    <h2>已有存档</h2>
    <div v-if="store.loadingList" class="muted">加载中…</div>
    <div v-else-if="store.stories.length === 0" class="muted">还没有存档。</div>
    <div v-else class="story-list">
      <button
        v-for="story in store.stories"
        :key="story.public_id"
        class="story-item"
        type="button"
        :disabled="store.creating || store.opening"
        @click="store.openStory(story.public_id)"
      >
        <div class="t">{{ story.title }}</div>
        <div class="m">
          {{ story.genre }} · {{ story.episode_count }} 集 · {{ storyStatusText(story.status) }}
        </div>
      </button>
    </div>
  </section>
</template>
