"use strict";

/**
 * Directory entry point so `node --test tests/dashboards_js/` executes every
 * `*.test.js` suite under `tests/dashboards_js/` across Node 18-26+.
 */

const fs = require("node:fs");
const path = require("node:path");

function loadTestSuites(dirPath) {
  const entries = fs
    .readdirSync(dirPath, { withFileTypes: true })
    .sort((a, b) => a.name.localeCompare(b.name));

  for (const entry of entries) {
    const fullPath = path.join(dirPath, entry.name);
    if (entry.isDirectory()) {
      loadTestSuites(fullPath);
    } else if (entry.isFile() && entry.name.endsWith(".test.js")) {
      require(fullPath);
    }
  }
}

loadTestSuites(__dirname);
