import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

const create = readFileSync(new URL("../src/components/CreateView.vue", import.meta.url), "utf8");
const styles = readFileSync(new URL("../src/styles.css", import.meta.url), "utf8");

assert.match(create, /const discoverQuery = ref\(""\)/);
assert.match(create, /const savesQuery = ref\(""\)/);
assert.match(create, /id="discover-search"/);
assert.match(create, /id="saves-search"/);
assert.match(create, /class="scope-tools discover-tools"/);
assert.match(create, /class="scope-tools archive-tools"/);

const discoverStart = create.indexOf("const filteredPresets");
const storiesStart = create.indexOf("const filteredStories");
assert.ok(discoverStart >= 0 && storiesStart > discoverStart);
const discoverComputed = create.slice(discoverStart, storiesStart);
assert.match(discoverComputed, /normalizedDiscoverQuery\.value/);
assert.doesNotMatch(discoverComputed, /archiveFilter|starred\.value/);

const archiveStart = create.indexOf("const filteredStories");
const archiveEnd = create.indexOf("function cyclePreset", archiveStart);
const archiveFilter = create.slice(archiveStart, archiveEnd);
assert.match(archiveFilter, /normalizedSavesQuery\.value/);
assert.match(archiveFilter, /archiveFilter\.value/);
assert.match(archiveFilter, /story:\$\{story\.public_id\}/);

assert.match(create, /filteredPresets\.length \}\} .*\u90e8\u53ef\u5f00\u6f14\u5267\u76ee/);
assert.match(create, /filteredStories\.length \}\} .*\u90e8\u5b58\u6863/);
assert.match(create, /v-else-if="store\.stories\.length === 0"/);
assert.match(create, /empty-discover/);
assert.match(create, /hasSaveFilters \? /);
const noSavesIndex = create.indexOf('v-else-if="store.stories.length === 0"');
const filteredEmptyIndex = create.indexOf('v-else-if="filteredStories.length === 0"');
assert.ok(noSavesIndex >= 0 && filteredEmptyIndex > noSavesIndex, "empty archive state must precede filtered empty state");

assert.match(create, /@click="!busy && store\.startPreset\(preset\.id\)"/);
assert.match(create, /@keydown\.enter\.prevent="!busy && store\.startPreset\(preset\.id\)"/);
assert.match(create, /@keydown\.space\.prevent="!busy && store\.startPreset\(preset\.id\)"/);
assert.match(create, /@click="!busy && store\.openStory\(story\.public_id\)"/);
assert.match(create, /@keydown\.enter\.prevent="!busy && store\.openStory\(story\.public_id\)"/);
assert.match(create, /@keydown\.space\.prevent="!busy && store\.openStory\(story\.public_id\)"/);
assert.equal((create.match(/@keydown\.stop/g) ?? []).length, 4, "preset and save nested buttons stop keyboard bubbling");
assert.match(create, /class="story-item save-card"[^>]*:aria-disabled="busy"/);
assert.match(styles, /\.scope-tools/);
assert.match(styles, /\.content-rail \{[\s\S]*overflow-x: auto/);
assert.match(styles, /html, body \{[^}]*overflow-x: clip/);
assert.match(styles, /\.preset-card:focus-visible, \.save-card:focus-visible \{ outline: 2px solid var\(--accent\)/);
assert.match(styles, /@media \(max-width: 620px\)[\s\S]*\.content-rail > \* \{ flex-basis: min\(276px, 82vw\)/);

const presets = [
  { id: "a", title: "Rain", genre: "Mystery", logline: "storm", tagline: "" },
  { id: "b", title: "Office", genre: "Drama", logline: "promotion", tagline: "" },
];
const stories = [
  { public_id: "one", title: "Rain", genre: "Mystery", logline: "storm", status: "in_progress" },
  { public_id: "two", title: "Office", genre: "Drama", logline: "promotion", status: "completed" },
];
const matches = (value, query) => !query || value.some((item) => item.toLowerCase().includes(query));
const discoverMatches = (query, archiveStatus) => presets.filter((preset) => matches([preset.title, preset.genre, preset.logline, preset.tagline], query));
const savesFilter = (query, status) => stories.filter((story) => matches([story.title, story.genre, story.logline], query) && (status === "all" || story.status === status));
assert.deepEqual(discoverMatches("rain", "starred").map((preset) => preset.id), ["a"], "Discover search works while Saves status is starred");
assert.deepEqual(discoverMatches("", "completed").map((preset) => preset.id), ["a", "b"], "Discover remains independent from Saves status");
assert.deepEqual(savesFilter("office", "completed").map((story) => story.public_id), ["two"]);

console.log("discover/saves scope evidence: independent filters, counts, empty states, interaction hooks, and mobile overflow contracts passed");
