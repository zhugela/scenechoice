import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

const create = readFileSync(new URL("../src/components/CreateView.vue", import.meta.url), "utf8");
const styles = readFileSync(new URL("../src/styles.css", import.meta.url), "utf8");

// A live in-progress save is the only data source for the first-screen continue entry.
assert.match(create, /const latestInProgressStory = computed\(\(\) => orderedStories\.value\.find\(\(story\) => story\.status === "in_progress"\)/);
assert.match(create, /<section v-if="latestInProgressStory" class="continue-save" aria-label="继续游玩">/);
assert.match(create, /\{\{ latestInProgressStory\.title \}\}/);
assert.match(create, /\{\{ latestInProgressStory\.genre \}\} · 你的故事/);
assert.match(create, /storyProgressText\(latestInProgressStory\.status, latestInProgressStory\.episode_count\)/);

// Click and Enter share one guarded action and open the exact public id from the list response.
assert.match(create, /async function continueLatestStory\(\): Promise<void>/);
assert.match(create, /await store\.openStory\(story\.public_id\)/);
assert.match(create, /@click="continueLatestStory"/);
assert.match(create, /@keydown\.enter\.prevent="continueLatestStory"/);
assert.match(create, /:disabled="busy \|\| continuingStoryId !== null"/);
assert.match(create, /continuingStoryId\.value = story\.public_id/);

// Keep the card readable at the mobile acceptance width without horizontal overflow.
assert.match(styles, /\.continue-save\s*\{/);
assert.match(styles, /\.continue-save-button\s*\{[^}]*min-width: 132px/);
assert.match(styles, /@media \(max-width: 480px\)[\s\S]*\.continue-save\s*\{[^}]*flex-direction: column/);
assert.match(styles, /@media \(max-width: 480px\)[\s\S]*\.continue-save-button\s*\{[^}]*width: 100%/);

console.log("continue latest evidence: live in-progress card, exact id opening, keyboard guard, and mobile layout passed");
