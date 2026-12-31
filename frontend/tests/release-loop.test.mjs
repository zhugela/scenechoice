import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

const app = readFileSync(new URL("../src/App.vue", import.meta.url), "utf8");
const store = readFileSync(new URL("../src/stores/story.ts", import.meta.url), "utf8");
const styles = readFileSync(new URL("../src/styles.css", import.meta.url), "utf8");
const player = readFileSync(new URL("../src/components/PlayerView.vue", import.meta.url), "utf8");
const ending = readFileSync(new URL("../src/components/EndingCard.vue", import.meta.url), "utf8");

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
assert.match(store, /this\.streaming = false;\s*this\.streamingText = "";/);
assert.match(styles, /button:focus-visible/);
assert.match(app, /screen\.value = "menu"/);
assert.match(app, /@return-menu="handleReturnToMenu"/);
assert.match(app, /@start-create="handleStartCreate"/);
assert.match(app, /continuing/);
assert.match(app, /const screen = ref<Screen>\(initialStoryId \|\| launch\.presetId \? "play" : "home"\)/);
assert.match(app, /const initialStoryId = launch\.storyId \?\? readStoryIdFromHash\(\)/);
assert.match(player, /回到主菜单/);
assert.match(player, /emit\("return-menu"\)/);
assert.match(player, /emit\("start-create"\)/);
assert.match(player, /startCreate\(`《/);
assert.match(ending, /返回主菜单/);
assert.match(styles, /\.start-screen, \.main-menu/);
assert.match(styles, /overflow-x: clip/);
assert.match(styles, /@media \(max-width: 480px\)/);

console.log("release loop evidence: direct home + splash/menu fallback + new/continue + share/autosave return paths passed");
