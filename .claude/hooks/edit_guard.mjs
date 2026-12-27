// PreToolUse Edit|Write|MultiEdit|NotebookEdit: prevention for file tools.
import { start, loadState, rel, matchAny, isGuarded, frozenIndex, deny, allow, logHit, git, activePacket, isWorker, findSecret, same } from './lib.mjs';
import { parseFeature } from '../harness/features.mjs';

const { input, r, cfg } = start();
const ti = input.tool_input || {};
const p = rel(r, ti.file_path || ti.notebook_path);
if (!p || p.startsWith('..')) allow();

const state = loadState(r);
const fix = (rule, msg) => { logHit(r, rule, p); deny(`[harness ${rule}] ${msg}`); };

// 1. Guarded paths. A worker may write only inside its own out_dir.
if (isGuarded(p, cfg)) {
  const pk = isWorker(input) ? activePacket(r, state) : null;
  if (!(pk && p.startsWith(pk.out_dir))) fix('R-guarded', `${p} is a guarded path (hooks, config, harness records, .env). Only the harness CLI or a human changes it.`);
}

// 2. Frozen tests, fixtures and runner config.
const hit = Object.entries(frozenIndex(r, state)).find(([f]) => same(f, p));
if (hit) {
  const [, fz] = hit;
  fix('R-frozen', fz.sha === null
    ? `${p} didn't exist when ${fz.feature} was frozen, and adding it could change how the locked tests run. Put unit fixtures under tests/unit/, or ask the human to reopen red.`
    : `${p} is frozen in ${fz.feature} (${state.features[fz.feature].state}). If the test is wrong: stop, return status "needs-red-reopen" and name the ISS.`);
}

// 3. A feature in state "invalid" accepts no work until restored.
for (const [fid, f] of Object.entries(state.features)) {
  if (f.state !== 'invalid') continue;
  let paths = []; try { paths = parseFeature(r, fid).paths; } catch {}
  if (paths.some(x => matchAny(p, [x.path]))) fix('R-invalid', `${fid} is invalid (a locked test was changed). Run: node .claude/harness/harness.mjs restore ${fid}`);
}

// 4. No code edits on a protected branch.
const branch = git(r, ['branch', '--show-current']);
if ((cfg.protected_branches || []).includes(branch) && !matchAny(p, cfg.docs_globs || ['docs/**', '*.md'])) fix('R-branch', `code edit on protected branch ${branch}. Run: git switch -c feat/<name>`);

// 5. Secrets in new content.
const content = [ti.content, ti.new_string, ti.new_source, ...(ti.edits || []).map(e => e.new_string)].filter(Boolean).join('\n');
const s = findSecret(content, cfg);
if (s) fix('R-secret', `the content looks like a real key (${s}). Use an env var and add a placeholder to .env.example.`);
allow();
