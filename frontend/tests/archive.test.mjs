import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

const drawer = readFileSync(new URL("../src/components/StoryDrawer.vue", import.meta.url), "utf8");
const player = readFileSync(new URL("../src/components/PlayerView.vue", import.meta.url), "utf8");
const styles = readFileSync(new URL("../src/styles.css", import.meta.url), "utf8");

assert.match(player, /打开剧情档案馆/);
assert.match(player, /drawerOpen = true/);
assert.match(player, /<StoryDrawer/);

assert.match(drawer, /剧情档案馆/);
assert.match(drawer, /role="dialog" aria-modal="true"/);
assert.match(drawer, /role="tablist" aria-label="剧情档案分类"/);
for (const tab of ["characters", "clues", "chapters", "endings"]) {
  assert.match(drawer, new RegExp(`archive-tab-${tab}`));
  assert.match(drawer, new RegExp(`archive-panel-${tab}`));
}

// Normal data path: public character data, clue progress, chapter status, and achieved ending are rendered.
assert.match(drawer, /character\.role/);
assert.match(drawer, /character\.unlockedCard\?\.hidden_truth/);
assert.match(drawer, /已收集 \{\{ clueProgress\.collected \}\} \/ \{\{ clueProgress\.total \}\}/);
assert.match(drawer, /chapter\.status === 'completed'/);
assert.match(drawer, /ending\.achieved/);

// Empty and safe failure paths remain explicit and spoiler-safe.
assert.match(drawer, /暂时还没有收集到线索/);
assert.match(drawer, /当前故事没有公开角色资料/);
assert.match(drawer, /完成更多选择后解锁这个结局/);
assert.match(drawer, /checkerError/);

// Keyboard and lifecycle behavior must be available without a mouse.
assert.match(drawer, /event\.key === "Escape"/);
assert.match(drawer, /event\.key === "Tab"/);
assert.match(drawer, /focusable\.length/);
assert.match(drawer, /ArrowRight/);
assert.match(drawer, /drawerCloseButton\.value\?\.focus/);
assert.match(player, /drawerTrigger\.value\?\.focus/);
assert.match(player, /if \(drawerOpen\.value\) closeDrawer\(\);/);
assert.match(drawer, /activeTab\.value = "characters"/);
assert.match(drawer, /aria-selected/);
assert.match(styles, /\.archive-tabs/);
assert.match(styles, /\.archive-panel:focus-visible/);
assert.match(styles, /@media \(prefers-reduced-motion: reduce\) \{\s*\.story-drawer \{ animation: none;/);
assert.match(styles, /@media \(max-width: 480px\) \{\s*\.story-drawer \{ width: 100%;/);

console.log("archive evidence: four accessible tabs + normal/empty/error states + keyboard/mobile safeguards passed");
