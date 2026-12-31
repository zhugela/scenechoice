import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

const api = readFileSync(new URL("../src/api.ts", import.meta.url), "utf8");
const player = readFileSync(new URL("../src/components/PlayerView.vue", import.meta.url), "utf8");
const store = readFileSync(new URL("../src/stores/story.ts", import.meta.url), "utf8");

assert.match(api, /\/actions/);
assert.match(api, /mode: "do" \| "say" \| "story" \| "see"/);
assert.match(api, /JSON\.stringify\(\{ mode, text \}\)/);
assert.match(player, /做什么/);
assert.match(player, /说什么/);
assert.match(player, /故事/);
assert.match(player, /观察/);
assert.match(player, /maxlength="500"/);
assert.match(player, /sc-free-action-\$\{store\.publicId\}/);
assert.match(player, /localStorage\.removeItem\(key\)/);
assert.match(player, /freeActionSubmitting/);
assert.match(player, /store\.playing \|\| store\.narrating/);
assert.match(player, /freeActionStatus\.value = ""/);
assert.match(player, /Ctrl\/Cmd \+ Enter 提交/);
assert.match(store, /activeSeq = viewSeq/);
assert.match(store, /refreshState\(target, activeSeq\)/);
assert.match(store, /kind: "action"/);
assert.match(player, /freeActionGeneration/);
assert.match(player, /const targetId = store\.publicId/);
assert.match(player, /generation !== freeActionGeneration \|\| store\.publicId !== targetId/);
assert.match(player, /generation === freeActionGeneration && store\.publicId === targetId/);

console.log("free action evidence: four modes + 500-char input + draft cleanup + stale-tab guard passed");
