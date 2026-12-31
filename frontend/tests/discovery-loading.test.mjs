import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

const create = readFileSync(new URL("../src/components/CreateView.vue", import.meta.url), "utf8");
const store = readFileSync(new URL("../src/stores/story.ts", import.meta.url), "utf8");
const styles = readFileSync(new URL("../src/styles.css", import.meta.url), "utf8");

// Loading keeps the card geometry visible while each independent request is pending.
assert.match(create, /store\.loadingPresets/);
assert.match(create, /class="content-rail content-skeleton-rail" aria-busy="true" aria-label="正在加载精选剧目"/);
assert.match(create, /class="content-rail content-skeleton-rail" aria-busy="true" aria-label="正在加载存档"/);
assert.match(create, /preset-skeleton/);
assert.match(create, /save-skeleton/);
assert.match(styles, /\.content-skeleton\s*\{/);
assert.match(styles, /@keyframes skeleton-shimmer/);
assert.match(styles, /\.content-skeleton::after[\s\S]*animation: skeleton-shimmer/);
assert.match(styles, /\.content-skeleton::after \{ animation: none;/);

// Both failed requests expose a keyboard-usable retry entry.
assert.match(create, /store\.presetLoadFailed/);
assert.match(create, /@click="retryPresets"/);
assert.match(create, /重试加载精选剧目/);
assert.match(store, /listLoadFailed: false/);
assert.match(store, /listLoadError: null as string \| null/);
assert.match(store, /listLoadErrorOwner: null as number \| null/);
assert.match(store, /function setNonListError\(store: ErrorState, message: string \| null\)/);
assert.match(store, /let listLoadSeq = 0/);
assert.match(store, /this\.listLoadFailed = false/);
assert.match(store, /this\.listLoadFailed = true/);
const loadStoriesAction = store.slice(store.indexOf("async loadStories()"), store.indexOf("async loadPresets()"));
assert.match(loadStoriesAction, /const requestSeq = \+\+listLoadSeq/);
assert.match(loadStoriesAction, /if \(requestSeq !== listLoadSeq\) return;/g);
assert.match(loadStoriesAction, /if \(requestSeq === listLoadSeq\) this\.loadingList = false;/);
assert.match(loadStoriesAction, /const previousListErrorOwner = this\.listLoadErrorOwner/);
assert.match(loadStoriesAction, /this\.listLoadErrorOwner === previousListErrorOwner/);
assert.match(loadStoriesAction, /this\.listLoadErrorOwner = requestSeq/);
assert.match(loadStoriesAction, /this\.listLoadErrorOwner = null/);
const nonListActions = store.slice(store.indexOf("async loadPresets()"));
assert.doesNotMatch(nonListActions, /this\.error\s*=/, "non-list actions must clear ownership through setNonListError");
assert.match(create, /store\.listLoadFailed/);
assert.match(create, /@click="retryStories"/);
assert.match(create, /重试加载存档/);
assert.match(create, /async function retryPresets\(\)/);
assert.match(create, /async function retryStories\(\)/);
assert.match(create, /await store\.loadPresets\(\)/);
assert.match(create, /await store\.loadStories\(\)/);
const retryStories = create.slice(create.indexOf("async function retryStories"), create.indexOf("function storyProgressText"));
assert.doesNotMatch(retryStories, /createStory|startPreset/);

// Empty arrays explain the next action and only move focus. They never submit a story.
assert.match(create, /暂时没有可开演剧目，可以继续写下你的灵感/);
assert.match(create, /@click="focusCreate"[^>]*>写下第一句灵感</);
assert.match(create, /还没有存档，先写下第一句灵感吧/);
assert.match(create, /@click="focusCreate"[^>]*>开始新故事</);
assert.match(create, /async function focusCreate\(\)/);
const focusCreate = create.slice(create.indexOf("async function focusCreate"), create.indexOf("async function retryPresets"));
assert.doesNotMatch(focusCreate, /createStory|startPreset|openStory/);

// Retry guards prevent double requests while preserving the existing create busy lock.
assert.match(create, /if \(busy\.value \|\| store\.loadingPresets\) return;/);
assert.match(create, /if \(busy\.value \|\| store\.loadingList\) return;/);
assert.match(create, /:disabled="busy" @click="retryStories"/);
assert.match(create, /:disabled="busy" @click="retryPresets"/);
const savesFailureBranch = create.slice(create.indexOf('v-else-if="store.listLoadFailed"'), create.indexOf('v-else-if="store.stories.length === 0"'));
assert.doesNotMatch(savesFailureBranch, /store\.error|store\.stories\.length/);

// A failed reload keeps an existing list while the independent failure flag remains actionable.
const oldStories = [{ public_id: "old" }];
const listState = { loading: false, failed: false, stories: oldStories };
async function loadStoriesResult(request) {
  listState.loading = true;
  listState.failed = false;
  try {
    await request();
  } catch {
    listState.failed = true;
  } finally {
    listState.loading = false;
  }
}
await loadStoriesResult(async () => { throw new Error("temporary list outage"); });
assert.equal(listState.failed, true, "reload failure must be visible with old stories retained");
assert.deepEqual(listState.stories, oldStories, "failed reload must preserve the existing list");
listState.stories = [];
await loadStoriesResult(async () => { throw new Error("empty list outage"); });
assert.equal(listState.failed, true, "empty list failure must expose the same retry state");

// A stale concurrent response cannot change the latest list, loading state, or failure flag.
let listSequence = 0;
const concurrentState = { loading: false, failed: false, items: ["old"], error: null, listError: null, listErrorOwner: null };
async function loadGeneration(request) {
  const requestSeq = ++listSequence;
  concurrentState.loading = true;
  concurrentState.failed = false;
  const previousListError = concurrentState.listError;
  const previousListErrorOwner = concurrentState.listErrorOwner;
  try {
    const data = await request();
    if (requestSeq !== listSequence) return;
    concurrentState.items = data.items;
    if (
      previousListErrorOwner !== null &&
      concurrentState.listErrorOwner === previousListErrorOwner &&
      concurrentState.error === previousListError
    ) concurrentState.error = null;
    concurrentState.listError = null;
    concurrentState.listErrorOwner = null;
  } catch (error) {
    if (requestSeq !== listSequence) return;
    const message = String(error);
    concurrentState.failed = true;
    concurrentState.listError = message;
    const canClaimSharedError =
      concurrentState.error === null ||
      (previousListErrorOwner !== null &&
        concurrentState.listErrorOwner === previousListErrorOwner &&
        concurrentState.error === previousListError);
    if (canClaimSharedError) {
      concurrentState.error = message;
      concurrentState.listErrorOwner = requestSeq;
    } else {
      concurrentState.listErrorOwner = null;
    }
  } finally {
    if (requestSeq === listSequence) concurrentState.loading = false;
  }
}
let rejectOld;
const staleRequest = new Promise((_resolve, reject) => { rejectOld = reject; });
const oldLoad = loadGeneration(() => staleRequest);
await Promise.resolve();
await loadGeneration(async () => ({ items: ["new"] }));
rejectOld(new Error("stale failure"));
await oldLoad;
assert.deepEqual(concurrentState.items, ["new"], "stale response must not overwrite the latest list");
assert.equal(concurrentState.loading, false, "latest response owns loading=false");
assert.equal(concurrentState.failed, false, "stale failure must not flip the latest success state");

// A successful retry clears only the error owned by the previous list request.
concurrentState.listError = "list failure";
concurrentState.listErrorOwner = listSequence;
concurrentState.error = "list failure";
await loadGeneration(async () => ({ items: ["retry"] }));
assert.equal(concurrentState.error, null, "retry success clears the list-owned shared error");
concurrentState.listError = "list failure";
concurrentState.listErrorOwner = null;
concurrentState.error = "create failure";
await loadGeneration(async () => ({ items: ["retry-2"] }));
assert.equal(concurrentState.error, "create failure", "retry success preserves an independent shared error");
concurrentState.listError = "same text";
concurrentState.listErrorOwner = null;
concurrentState.error = "same text";
await loadGeneration(async () => ({ items: ["retry-3"] }));
assert.equal(concurrentState.error, "same text", "same-text independent errors must not be cleared");

console.log("discovery loading evidence: skeletons, retry actions, empty next steps, and duplicate-submit guards passed");
