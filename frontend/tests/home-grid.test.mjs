import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

const styles = readFileSync(new URL("../src/styles.css", import.meta.url), "utf8");
const view = readFileSync(new URL("../src/components/CreateView.vue", import.meta.url), "utf8");
assert.match(view, /class="preset-grid content-rail"/);
assert.match(view, /class="preset-card"/);
assert.match(styles, /@media \(min-width: 1200px\) \{[\s\S]*\.preset-grid\.content-rail \{[\s\S]*grid-template-columns: repeat\(3, minmax\(0, 1fr\)\);[\s\S]*max-width: 1180px;/);
assert.match(styles, /@media \(min-width: 1200px\) \{[\s\S]*\.preset-grid\.content-rail > \.preset-card \{[\s\S]*min-width: 0;/);
assert.match(styles, /@media \(max-width: 620px\) \{ \.preset-grid \{ grid-template-columns: 1fr; \} \}/);
assert.match(styles, /@media \(max-width: 620px\) \{[\s\S]*\.preset-grid\.content-rail \{[\s\S]*display: grid;[\s\S]*grid-template-columns: minmax\(0, 1fr\);[\s\S]*overflow-x: visible;/);
assert.match(styles, /@media \(max-width: 620px\) \{[\s\S]*\.preset-grid\.content-rail > \.preset-card \{[\s\S]*width: 100%;[\s\S]*min-width: 0;/);
assert.doesNotMatch(styles, /preset-grid\.content-rail[^}]*overflow-x:\s*auto/);
console.log("home featured grid contract passed");
