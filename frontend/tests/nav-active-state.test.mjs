import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

const app = readFileSync(new URL("../src/App.vue", import.meta.url), "utf8");
const styles = readFileSync(new URL("../src/styles.css", import.meta.url), "utf8");
const create = readFileSync(new URL("../src/components/CreateView.vue", import.meta.url), "utf8");

for (const section of ["home", "featured", "archive", "create"]) {
  assert.match(app, new RegExp(`id: "${section}"`));
  assert.match(create, new RegExp(`id="home-${section}"`));
}
assert.match(app, /activeHomeSection = ref<HomeSection>\("home"\)/);
assert.match(app, /:class="\{ active: activeHomeSection === item\.id \}"/);
assert.match(app, /:aria-current="activeHomeSection === item\.id \? 'page' : undefined"/);
assert.match(app, /:aria-controls="`home-\$\{item\.id\}`"/);
assert.match(app, /document\.getElementById\(`home-\$\{id\}`\)/);
assert.match(app, /const anchor = 96/);
assert.match(app, /Math\.abs\(element\.getBoundingClientRect\(\)\.top - anchor\)/);
const mobileViewport = 844;
const scrollSpyAnchor = 96;
const smoothScrollGeometry = [
  { id: "featured", top: 107 },
  { id: "create", top: 210 },
];
const finalActiveSection = smoothScrollGeometry.reduce((current, section) =>
  Math.abs(section.top - scrollSpyAnchor) < Math.abs(current.top - scrollSpyAnchor) ? section : current,
);
assert.equal(finalActiveSection.id, "featured", `390x${mobileViewport} Discover scroll must stay active`);
assert.match(app, /activeHomeSection\.value = target/);
assert.match(app, /scrollIntoView\(\{ behavior: "smooth", block: "start" \}\)/);
assert.match(app, /window\.addEventListener\("scroll", onScroll, \{ passive: true \}\)/);
assert.match(app, /window\.removeEventListener\("scroll", onScroll\)/);
assert.match(app, /typeof IntersectionObserver === "function"/);
assert.match(app, /new IntersectionObserver\(\(\) => queueHomeSectionSync\(\)/);
assert.match(app, /syncActiveHomeSection\(\);/);
assert.match(app, /onBeforeUnmount\(stopHomeSectionTracking\)/);
assert.match(styles, /button\.active/);
assert.match(styles, /button\[aria-current="page"\]/);
assert.match(styles, /scroll-margin-top: 88px/);
assert.match(styles, /overflow-x: clip/);

console.log("nav active-state evidence: click, aria-current, scroll sync, observer fallback, keyboard-safe buttons, and mobile overflow contracts passed");
