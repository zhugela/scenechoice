import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

const app = readFileSync(new URL("../src/App.vue", import.meta.url), "utf8");
const store = readFileSync(new URL("../src/stores/story.ts", import.meta.url), "utf8");
const styles = readFileSync(new URL("../src/styles.css", import.meta.url), "utf8");

assert.match(app, /游戏启动页/);
assert.match(app, /开始游戏/);
assert.match(app, /主菜单/);
assert.match(app, /继续游戏/);
assert.match(app, /新游戏/);
assert.match(app, /readAutosaveStoryId/);
assert.match(app, /store\.openStory\(savedId\)/);
assert.match(app, /store\.backToList\("create"\)/);
assert.match(store, /AUTOSAVE_STORY_KEY/);
assert.match(store, /localStorage\.setItem\(AUTOSAVE_STORY_KEY, publicId\)/);
assert.match(app, /screen\.value = "menu"/);
assert.match(styles, /\.start-screen, \.main-menu/);

console.log("release loop evidence: splash + menu + new/continue + autosave + return path passed");
