#!/usr/bin/env node
// Runs both unit suites and writes one JUnit report, because `harness verify` accepts a single unit command.
//   tests/unit/api -> pytest    tests/unit/web -> Vitest
// Usage: node .claude/run-unit-tests.mjs [report.xml]
// Lives in .claude/ so agents can't edit it (edit_guard R-guarded). install.mjs doesn't touch it on upgrade.
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { spawnSync } from 'node:child_process';

const out = process.argv[2];
const BASE = 'tests/unit';
const VITEST = 'node_modules/vitest/vitest.mjs';
const tmp = fs.mkdtempSync(path.join(os.tmpdir(), 'howsure-unit-'));
const suites = [
  { name: 'api', argv: x => ['python3', '-m', 'pytest', '-q', '-p', 'no:cacheprovider', `--junitxml=${x}`, `${BASE}/api`] },
  { name: 'web', argv: x => [process.execPath, VITEST, 'run', '--reporter=default', '--reporter=junit', `--outputFile.junit=${x}`, `${BASE}/web`] },
];

const ignored = n => /^(\.|__pycache__$|__init__\.py$|conftest\.py$)/.test(n);
const hasFiles = d => fs.existsSync(d) && fs.readdirSync(d, { withFileTypes: true }).some(e => !ignored(e.name) && (e.isDirectory() ? hasFiles(path.join(d, e.name)) : true));

let bad = false;
const fail = m => { bad = true; console.error(`unit tests: ${m}`); };
const reports = [];

// A test outside api/ and web/ would never run, so it must not pass silently.
const stray = fs.existsSync(BASE) ? fs.readdirSync(BASE).filter(n => !ignored(n) && !suites.some(s => s.name === n)) : [];
if (stray.length) fail(`${stray.map(n => `${BASE}/${n}`).join(', ')} would not run. Move it into ${BASE}/api or ${BASE}/web`);

for (const s of suites) {
  if (!hasFiles(`${BASE}/${s.name}`)) { console.log(`unit tests: ${s.name}: none yet`); continue; }
  if (s.name === 'web' && !fs.existsSync(VITEST)) { fail('web: Vitest is not installed at the repo root (npm install)'); continue; }
  const xml = path.join(tmp, `${s.name}.xml`);
  const [cmd, ...args] = s.argv(xml);
  const res = spawnSync(cmd, args, { stdio: 'inherit' });
  if (res.error) fail(`${s.name}: ${res.error.message}`);
  else if (res.status !== 0) fail(`${s.name}: exit ${res.status}`);
  const found = fs.existsSync(xml) ? fs.readFileSync(xml, 'utf8').match(/<testsuite\b[\s\S]*<\/testsuite>/) : null;
  if (found) reports.push(found[0]); else fail(`${s.name}: no test report`);
}
if (out) fs.writeFileSync(out, `<?xml version="1.0" encoding="utf-8"?>\n<testsuites>\n${reports.join('\n')}\n</testsuites>\n`);
fs.rmSync(tmp, { recursive: true, force: true });
process.exit(bad ? 1 : 0);
