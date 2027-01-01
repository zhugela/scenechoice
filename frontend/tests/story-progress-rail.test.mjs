import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

const view = readFileSync(new URL("../src/components/PlayerView.vue", import.meta.url), "utf8");
const styles = readFileSync(new URL("../src/styles.css", import.meta.url), "utf8");
assert.match(view, /const progressSummary = computed\(\(\) =>/);
assert.match(view, /Number\.isInteger\(raw\?\.collected\) && raw\.collected >= 0/);
assert.match(view, /raw\.total >= collected/);
assert.match(view, /class="progress-summary" aria-label="非剧透进度摘要"/);
assert.match(view, /线索收集/);
assert.doesNotMatch(view, /progress-summary[^\n]*secret|progress-summary[^\n]*ending/i);
assert.match(styles, /\.progress-summary \{ display: grid; grid-template-columns: 1fr auto;/);
console.log("non-spoiler progress rail contract passed");
