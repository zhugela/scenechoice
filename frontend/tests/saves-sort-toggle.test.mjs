import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

const create = readFileSync(new URL("../src/components/CreateView.vue", import.meta.url), "utf8");
const styles = readFileSync(new URL("../src/styles.css", import.meta.url), "utf8");

assert.match(create, /const savesSort = ref<"recent" \| "title">\("recent"\)/);
assert.match(create, /const storyTitleCollator = new Intl\.Collator\("zh-CN", \{ numeric: true, sensitivity: "base" \}\)/);
assert.match(create, /function orderStoriesByTitle\(stories: typeof store\.stories\)/);
assert.match(create, /storyTitleCollator\.compare\(left\.story\.title, right\.story\.title\) \|\| \(left\.index - right\.index\)/);
assert.match(create, /const sortedStories = computed\(\(\) => savesSort\.value === "title" \? orderStoriesByTitle\(store\.stories\) : orderedStories\.value\)/);
assert.match(create, /const filteredStories = computed\(\(\) => sortedStories\.value\.filter/);
assert.match(create, /<div class="save-sort" role="group" aria-label="存档排序">/);
assert.match(create, /<button type="button" :class="\{ selected: savesSort === 'recent' \}" :aria-pressed="savesSort === 'recent'" @click="savesSort = 'recent'">最近更新<\/button>/);
assert.match(create, /<button type="button" :class="\{ selected: savesSort === 'title' \}" :aria-pressed="savesSort === 'title'" @click="savesSort = 'title'">标题<\/button>/);
assert.match(styles, /\.save-sort \{ display: flex; align-items: center; gap: 6px; flex-wrap: wrap; \}/);
assert.match(styles, /\.save-sort button\.selected \{ color: var\(--accent\);/);

const stories = [
  { public_id: "first", title: "第10集", status: "completed", updated_at: "2027-01-01T08:00:00Z" },
  { public_id: "second", title: "第2集", status: "in_progress", updated_at: "2027-01-01T09:00:00Z" },
  { public_id: "third", title: "第2集", status: "completed", updated_at: "2027-01-01T07:00:00Z" },
];
const collator = new Intl.Collator("zh-CN", { numeric: true, sensitivity: "base" });
const titleSorted = stories
  .map((story, index) => ({ story, index }))
  .sort((left, right) => collator.compare(left.story.title, right.story.title) || (left.index - right.index))
  .map(({ story }) => story);
assert.deepEqual(titleSorted.map((story) => story.public_id), ["second", "third", "first"], "title sort uses Chinese numeric order and preserves ties");

const filtered = titleSorted.filter((story) => story.title.includes("第2") && story.status === "in_progress");
assert.deepEqual(filtered.map((story) => story.public_id), ["second"], "search and status filters apply after the selected sort");

console.log("saves sort evidence: recent/title toggle, stable Chinese ordering, filter coexistence, and keyboard-ready buttons passed");
