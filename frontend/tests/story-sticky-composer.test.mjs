import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

const styles = readFileSync(new URL("../src/styles.css", import.meta.url), "utf8");
const view = readFileSync(new URL("../src/components/PlayerView.vue", import.meta.url), "utf8");

assert.match(styles, /@media \(min-width: 1200px\) \{ \.free-action \{ position: sticky; bottom: max\(16px, env\(safe-area-inset-bottom\)\);/);
assert.match(styles, /\.free-action \{ position: sticky;[^}]*z-index: 8;/);
assert.match(styles, /@media \(max-width:899px\).*\.play-workbench \{ display:block; \}/s);
assert.match(styles, /@media \(prefers-reduced-motion: reduce\) \{ \.free-action \{ scroll-behavior: auto; \} \}/);
assert.match(view, /class="free-action" aria-labelledby="free-action-title"/);
assert.match(view, /@click="submitFreeAction"/);
assert.match(view, /aria-label="自由行动内容"/);
console.log("sticky composer contract passed");
