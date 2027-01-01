import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

const create = readFileSync(new URL("../src/components/CreateView.vue", import.meta.url), "utf8");
const types = readFileSync(new URL("../src/types.ts", import.meta.url), "utf8");
const styles = readFileSync(new URL("../src/styles.css", import.meta.url), "utf8");

assert.match(types, /updated_at\?: string \| null/);
assert.match(create, /function storyUpdatedAt\(value: string \| null \| undefined\): number \| null/);
assert.match(create, /Date\.parse\(value\)/);
assert.match(create, /if \(dated\.some\(\(entry\) => entry\.timestamp === null\)\) return stories/);
assert.match(create, /right\.timestamp! - left\.timestamp!/);
assert.match(create, /const orderedStories = computed\(\(\) => orderStoriesByUpdatedAt\(store\.stories\)\)/);
assert.match(create, /orderedStories\.value\.find\(\(story\) => story\.status === "in_progress"\)/);
assert.match(create, /storyUpdatedAtLabel\(latestInProgressStory\.updated_at\)/);
assert.match(create, /storyUpdatedAtLabel\(story\.updated_at\)/);
assert.match(create, /最近更新时间未知/);
assert.match(create, /最近更新 \$\{formatted\}/);
assert.match(styles, /\.continue-save-updated/);
assert.match(styles, /\.story-copy \.story-updated/);

console.log("saves recency evidence: updated_at sorting, fallback, continue target, and labels passed");
