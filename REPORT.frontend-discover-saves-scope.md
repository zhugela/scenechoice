# Discover / Saves scope delivery report

- Rating: 5/10 (scope 1, contract 0, logic 1, verification 2, risk 1) -> L1.
- PASS: Discover now owns `discoverQuery` and filters only the preset rail by its search term.
- PASS: Saves now owns `savesQuery` plus status/starred filters. Saves controls no longer alter Discover results.
- PASS: Both sections expose filtered result counts. Empty states distinguish no catalog, no saves, and no matches for the active filter.
- PASS: Existing click, Enter-key activation, star buttons, and share/start actions remain in place.
- PASS: Mobile rail overflow remains contained by the existing 390px-safe `overflow-x: clip` and touch-rail rules.
- Evidence: `npm run typecheck`, `npm run build`, and `node --test tests/*.test.mjs` all exited 0. Frontend tests passed 7/7, including `discover-saves-scope.test.mjs`.
- Changed files: `frontend/src/components/CreateView.vue`, `frontend/src/styles.css`, `frontend/tests/discover-saves-scope.test.mjs`.
- Residual risk: no live browser screenshot was captured in this batch. Browser-level visual verification remains for the independent verify pass.
- Mutation evidence: adding an `archiveFilter` dependency to Discover made the scope test fail (exit 1); changing the no-saves guard made the empty-state test fail (exit 1). Both mutations were reverted.
