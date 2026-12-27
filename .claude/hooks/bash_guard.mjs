// Bash, before and after.
// Before: refuse what is clearly wrong, ask the human about risky commands, snapshot the tree.
// After (success or failure): look at what actually changed. Locked test changed -> feature "invalid".
import fs from 'node:fs';
import path from 'node:path';
import { start, loadState, saveState, H, frozenIndex, sha256File, deny, ask, block, allow, logHit, logEvent, isWorker, writeJSON, readJSON, parseCli, git, dirtyFiles, isGuarded, isEnvFile, matchAny, activePacket, findSecret, SCRATCH, safeState } from './lib.mjs';

const { input, r, cfg } = start();
const cmd = (input.tool_input || {}).command || '';
const event = input.hook_event_name;
const worker = isWorker(input);
const cli = parseCli(cmd, r);
const HUMAN = ['accept', 'reopen-red', 'repair', 'unlock'];
const onProtected = () => (cfg.protected_branches || []).includes(git(r, ['branch', '--show-current']));
const single = !/[;&|`<>\n]|\$\(/.test(cmd);
const gitMove = single && /^\s*git\s+(switch|checkout|pull|merge|rebase|cherry-pick|reset|stash)\b/.test(cmd);
const snapFile = H(r, 'tmp', `bash-${String(input.tool_use_id || 'last').replace(/[^\w-]/g, '')}.json`);

function guardedNow() {
  const files = git(r, ['ls-files', '-co', '--exclude-standard', '-z'], { raw: true }).split('\0').filter(p => p && !p.startsWith('.harness/') && isGuarded(p, cfg));
  try { for (const n of fs.readdirSync(r)) if (isEnvFile(n)) files.push(n); } catch {}
  const walk = d => { try { for (const e of fs.readdirSync(path.join(r, d), { withFileTypes: true })) e.isDirectory() ? walk(`${d}/${e.name}`) : files.push(`${d}/${e.name}`); } catch {} };
  walk('.claude');
  return Object.fromEntries([...new Set(files)].map(p => [p, sha256File(path.join(r, p))]));
}
const dirtyNow = () => Object.fromEntries(dirtyFiles(r).filter(p => !matchAny(p, SCRATCH)).slice(0, 3000).map(p => [p, sha256File(path.join(r, p))]));

if (event === 'PreToolUse') {
  const no = (rule, msg, d = '') => { logHit(r, rule, d); deny(`[harness ${rule}] ${msg}`); };
  if (cli) {
    if (worker && !['status', 'analyze'].includes(cli.sub)) no('R-worker-cli', 'workers cannot change harness records. Return status "needs-red-reopen" or "blocked" instead.', cli.sub);
    if (HUMAN.includes(cli.sub)) { logHit(r, 'R-human', cli.sub); ask(`[harness R-human] "${cli.sub}" is your decision. Approve it only if you mean it.`); }
    allow();
  }
  if (/node\s+\S*harness\.mjs"?\s+(brief|record-red|freeze|verify|regress|reopen-red|restore|accept|retro|repair|unlock)\b/.test(cmd)) no(worker ? 'R-worker-cli' : 'R-cli', worker ? 'workers cannot change harness records.' : 'run the harness command on its own: no cd, chaining, pipes or redirects.', cmd);
  const state = loadState(r);
  if (/\b(curl|wget)\b[^|]*\|\s*(sudo\s+)?(ba|z|da)?sh\b/.test(cmd)) no('R-pipe-sh', 'piping a download into a shell is blocked. Download, read, then run.');
  if (/\b(cat|less|more|head|tail|grep|rg|sed|awk|strings|xxd|base64|od|nl|bat)\b[^;&|]*(^|[\s'"=/])\.env(?!\.(example|sample|template)\b)(\.[\w-]+)?(?=$|[\s'";|&])/.test(cmd)) no('R-env', 'printing .env values is blocked. To list names only: cut -d= -f1 .env');
  if (/\.harness\/sessions/.test(cmd) && state.active_run?.role !== 'retro') no('R-read', 'session logs are read only during a retro.');
  const writes = /(\bsed\s+(-\S+\s+)*-\w*i|\bperl\s+-\w*i|\btee\b|(^|[^0-9&=-])>{1,2}\s*[^&\s]|\b(mv|cp|rm|chmod|truncate|dd|ln|unlink|install)\b|python3?\s+-c|node\s+-e)/.test(cmd);
  if (writes) {
    const words = cmd.split(/[\s'"=;&|<>()]+/).filter(Boolean).map(w => w.replace(/^\.\//, ''));
    const named = Object.keys(frozenIndex(r, state)).find(p => words.some(w => w === p || w.endsWith('/' + p) || (/\bcd\s/.test(cmd) && w === path.basename(p))));
    if (named) no('R-frozen', `command writes frozen file ${named}. Locked tests cannot change during green.`, named);
    if (/\.harness\/(state|status)\.json|\.harness\/(baselines|briefs|backup)|\.claude\/(hooks|settings|harness)/.test(cmd)) no('R-guarded', 'command writes a guarded harness path.', cmd);
  }
  writeJSON(snapFile, { head: git(r, ['rev-parse', 'HEAD']), frozen: Object.fromEntries(Object.keys(frozenIndex(r, state)).map(p => [p, sha256File(path.join(r, p))])), guarded: guardedNow(), dirty: dirtyNow() });
  for (const [name, re] of Object.entries(cfg.hard_stops || {})) if (new RegExp(re).test(cmd)) { logHit(r, 'R-hardstop', name); ask(`[harness R-hardstop] "${name}" needs your approval.`); }
  if (/\bgit\s+(-\S+\s+)*push\b/.test(cmd) && onProtected()) { logHit(r, 'R-hardstop', 'push from protected branch'); ask('[harness R-hardstop] pushing from a protected branch needs your approval.'); }
  allow();
}

// PostToolUse, or PostToolUseFailure: a command that fails can still have changed files.
if (event === 'PostToolUseFailure') logEvent(r, 'bash', cmd, 'failed', String(input.error || ''), safeState(r).active_run?.run_id);
const snap = readJSON(snapFile, null);
try { fs.unlinkSync(snapFile); } catch {}
if (cli) allow();
const say = [];
let state;
try { state = loadState(r); } catch (e) { logHit(r, 'R-tamper', cmd); block(`[harness R-tamper] ${e.message}`); }

const moved = gitMove && snap && git(r, ['rev-parse', 'HEAD']) !== snap.head; // branch switch or pull: verify re-checks hashes later
if (!moved) {
  let idx;
  try { idx = frozenIndex(r, state); } catch (e) { logHit(r, 'R-tamper', cmd); block(`[harness R-tamper] ${e.message}`); }
  const hit = new Set();
  for (const [p, { feature, sha }] of Object.entries(idx)) {
    const is = sha256File(path.join(r, p));
    if (is === sha || (snap?.frozen && (snap.frozen[p] ?? null) === is)) continue; // unchanged by this command (another branch, say); verify checks hashes itself
    const f = state.features[feature];
    if (f.state !== 'invalid') { f.prev_state = f.state; f.history.push({ ts: new Date().toISOString(), from: f.state, to: 'invalid', note: `bash changed ${p}` }); f.state = 'invalid'; }
    hit.add(feature); say.push(`locked file ${p} changed, so ${feature} is now invalid`);
  }
  if (hit.size) { saveState(r, state); say.push(`the orchestrator must run: ${[...hit].map(f => `node .claude/harness/harness.mjs restore ${f}`).join(' ; ')}`); }
  if (snap) {
    const after = guardedNow();
    const g = [...new Set([...Object.keys(snap.guarded), ...Object.keys(after)])].filter(p => (snap.guarded[p] ?? null) !== (after[p] ?? null) && !idx[p]);
    if (g.length) say.push(`guarded file(s) changed: ${g.join(', ')}. Put them back (git checkout -- <file>) and tell the human`);
    const now = dirtyNow();
    const ch = Object.keys(now).filter(p => now[p] !== (snap.dirty[p] ?? undefined) && !idx[p] && !isGuarded(p, cfg));
    if (worker) {
      const pk = activePacket(r, state);
      const o = ch.filter(p => !pk || !matchAny(p, pk.allowed_paths));
      if (o.length) say.push(`changed outside this packet's allowed_paths: ${o.join(', ')}. Undo it`);
    } else if (onProtected()) {
      const o = ch.filter(p => !matchAny(p, cfg.docs_globs || ['docs/**', '*.md']));
      if (o.length) say.push(`code changed on a protected branch: ${o.slice(0, 10).join(', ')}. Move it to a branch: git switch -c feat/<name>`);
    }
    for (const p of ch) {
      let t = ''; try { const f = path.join(r, p); if (fs.statSync(f).size < 1e6) t = fs.readFileSync(f, 'utf8'); } catch {}
      const s = findSecret(t, cfg);
      if (s) say.push(`${p} contains what looks like a real key (${s}). Remove it and use an env var`);
    }
  }
}
if (say.length) { logHit(r, 'R-bash-detect', say.join('; ')); block(`[harness R-bash-detect] ${say.join('. ')}.`); }
allow();
