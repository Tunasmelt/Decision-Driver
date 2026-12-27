// Solo Harness: shared helpers. Zero dependencies, Node >= 20.
import fs from 'node:fs';
import path from 'node:path';
import crypto from 'node:crypto';
import { execFileSync } from 'node:child_process';

// ---------- input / replies ----------
export function out(obj) { process.stdout.write(JSON.stringify(obj)); process.exit(0); }
export const allow = () => process.exit(0);
const pre = (decision, reason) => out({ hookSpecificOutput: { hookEventName: 'PreToolUse', permissionDecision: decision, permissionDecisionReason: reason } });
export const deny = reason => pre('deny', reason);
export const ask = reason => pre('ask', reason);
export const block = reason => out({ decision: 'block', reason });
export const context = (event, text) => out({ hookSpecificOutput: { hookEventName: event, additionalContext: text } });

// A guard that crashes must not wave the action through. Exit 1 is non-blocking in Claude Code; exit 2 blocks.
export function readInput() {
  let event;
  const crash = e => {
    process.stderr.write(`[harness R-crash] ${e?.message || e}${e?.tamper ? '' : ' (hook error, action refused to stay safe)'}\n`);
    process.exit(event === undefined || event === 'PreToolUse' ? 2 : 1);
  };
  process.on('uncaughtException', crash);
  process.on('unhandledRejection', crash);
  const input = JSON.parse(fs.readFileSync(0, 'utf8'));
  event = input.hook_event_name;
  return input;
}

export const root = (input = {}) => process.env.CLAUDE_PROJECT_DIR || input.cwd || process.cwd();
export const configPath = r => path.join(r, '.claude', 'harness.config.json');
export const hasConfig = r => fs.existsSync(configPath(r));
export const loadConfig = r => JSON.parse(fs.readFileSync(configPath(r), 'utf8'));
// The harness's own source repo carries this marker so its hooks stay quiet there. Ignored once a config exists.
export const isSourceRepo = r => !hasConfig(r) && fs.existsSync(path.join(r, '.harness-source'));

// Common start for guards: input + config, or a safe answer when the project isn't configured.
export function start() {
  const input = readInput();
  const r = root(input);
  if (isSourceRepo(r)) allow();
  if (!hasConfig(r)) {
    if (input.hook_event_name !== 'PreToolUse') allow();
    const msg = '[harness R-no-config] .claude/harness.config.json is missing, so nothing is protected. Run install.mjs with --stack python|node, or copy a file from templates/ and edit it.';
    const t = input.tool_name || '';
    if (/^(Edit|Write|MultiEdit|NotebookEdit)$/.test(t)) {
      const p = rel(r, input.tool_input?.file_path || input.tool_input?.notebook_path);
      if (p.startsWith('docs/')) allow();
      deny(msg);
    }
    if (/^(Bash|Agent|Task)$/.test(t)) ask(msg);
    allow();
  }
  return { input, r, cfg: loadConfig(r) };
}

// ---------- files ----------
export const H = (r, ...p) => path.join(r, '.harness', ...p);
export function readJSON(file, fallback) { try { return JSON.parse(fs.readFileSync(file, 'utf8')); } catch { return fallback; } }
export function writeJSON(file, data) {
  fs.mkdirSync(path.dirname(file), { recursive: true });
  const tmp = `${file}.${process.pid}.tmp`;
  fs.writeFileSync(tmp, JSON.stringify(data, null, 2) + '\n');
  fs.renameSync(tmp, file);
}
export function sha256File(file) { try { return crypto.createHash('sha256').update(fs.readFileSync(file)).digest('hex'); } catch { return null; } }
export const sha256 = s => crypto.createHash('sha256').update(s).digest('hex');

// ---------- sealed records ----------
// State, status, baselines and packets carry a checksum. An edit that didn't come from the harness breaks it.
// This catches mistakes and shortcuts, not someone who recomputes the checksum on purpose.
const sealOf = data => { const { _seal, ...rest } = data; return sha256('solo-harness:' + JSON.stringify(rest)); };
export class TamperError extends Error { constructor(m) { super(m); this.tamper = true; } }
export function writeSealed(file, data) { const { _seal, ...rest } = data; writeJSON(file, { ...rest, _seal: sealOf(rest) }); }
export function readSealed(file, fallback) {
  if (!fs.existsSync(file)) return fallback;
  let d; try { d = JSON.parse(fs.readFileSync(file, 'utf8')); } catch { d = null; }
  if (!d || d._seal !== sealOf(d)) throw new TamperError(`${path.basename(file)} was changed outside the harness. Run: node .claude/harness/harness.mjs repair`);
  const { _seal, ...rest } = d;
  return rest;
}
export const emptyState = () => ({ features: {}, active_run: null });
export function loadState(r) {
  const f = H(r, 'state.json');
  if (!fs.existsSync(f) && fs.existsSync(H(r, 'baselines')) && fs.readdirSync(H(r, 'baselines')).length) {
    throw new TamperError('.harness/state.json is missing but locked baselines exist. Run: node .claude/harness/harness.mjs repair');
  }
  return readSealed(f, emptyState());
}
export function saveState(r, s) { writeSealed(H(r, 'state.json'), s); writeSealed(H(r, 'backup', 'state.json'), s); }
export const loadBaseline = (r, id) => readSealed(H(r, 'baselines', id, 'baseline.json'), null);
export function safeState(r) { try { return loadState(r); } catch { return emptyState(); } }

// ---------- paths ----------
export function rel(r, p) {
  if (!p) return '';
  const abs = path.isAbsolute(p) ? p : path.join(r, p);
  return path.relative(r, abs).split(path.sep).join('/');
}
const CI = process.platform === 'win32' || process.platform === 'darwin'; // case-insensitive file systems
export const same = (a, b) => CI ? a.toLowerCase() === b.toLowerCase() : a === b;
// Glob: **/ (any folders, or none), ** (anything), * (within a segment).
export function globToRe(g) {
  let re = '';
  for (let i = 0; i < g.length; i++) {
    const c = g[i];
    if (c === '*' && g[i + 1] === '*') { if (g[i + 2] === '/') { re += '(?:.*/)?'; i += 2; } else { re += '.*'; i++; } }
    else if (c === '*') re += '[^/]*';
    else if ('.+?^${}()|[]\\'.includes(c)) re += '\\' + c;
    else re += c;
  }
  return new RegExp('^' + re + '$', CI ? 'i' : '');
}
export const matchAny = (p, globs = []) => globs.some(g => globToRe(g).test(p));
const ENV_SAMPLES = ['**/.env.example', '**/.env.sample', '**/.env.template'];
export const isEnvFile = p => matchAny(p, ['**/.env', '**/.env.*']) && !matchAny(p, ENV_SAMPLES);
export const isGuarded = (p, cfg) => matchAny(p, ['.claude/**', '.harness/**', ...(cfg.guarded || [])]) && !matchAny(p, cfg.guarded_except || ENV_SAMPLES) || isEnvFile(p);
// Tool droppings that are never a scope problem.
export const SCRATCH = ['**/__pycache__/**', '**/.pytest_cache/**', '**/node_modules/**', '**/.vite/**', '**/.vitest/**', '**/coverage/**', '**/.coverage', '.harness/**'];

// ---------- git ----------
export function git(r, args, { raw = false } = {}) {
  try { const s = execFileSync('git', args, { cwd: r, encoding: 'utf8', stdio: ['ignore', 'pipe', 'ignore'], maxBuffer: 1e8 }); return raw ? s : s.trim(); }
  catch { return ''; }
}
export function dirtyFiles(r) {
  const parts = git(r, ['status', '--porcelain', '-z', '-uall'], { raw: true }).split('\0');
  const files = [];
  for (let i = 0; i < parts.length; i++) {
    if (!parts[i]) continue;
    files.push(parts[i].slice(3));
    if (/^[RC]/.test(parts[i])) files.push(parts[++i]); // rename/copy: next entry is the old name
  }
  return files;
}

// ---------- secrets ----------
export const SECRETS = {
  anthropic: 'sk-ant-[A-Za-z0-9_-]{20,}', openai: 'sk-(proj|svcacct)-[A-Za-z0-9_-]{20,}', github: 'gh[pousr]_[A-Za-z0-9]{30,}', 'github fine-grained': 'github_pat_[A-Za-z0-9_]{40,}',
  aws: '\\b(AKIA|ASIA)[A-Z0-9]{16}\\b', google: 'AIza[A-Za-z0-9_-]{35}', stripe: '\\b[rs]k_live_[A-Za-z0-9]{20,}', slack: 'xox[abpsr]-[A-Za-z0-9-]{20,}', supabase: 'sb_secret_[A-Za-z0-9_-]{20,}',
  'private key': '-----BEGIN [A-Z ]*PRIVATE KEY-----',
};
export const secretPatterns = cfg => ({ ...SECRETS, ...(cfg.secret_patterns || {}) });
export function findSecret(text, cfg) { for (const [n, re] of Object.entries(secretPatterns(cfg))) if (new RegExp(re).test(text)) return n; return null; }
export function redact(text) { let t = String(text); for (const re of Object.values(SECRETS)) t = t.replace(new RegExp(re, 'g'), '[secret]'); return t; }

// ---------- logs ----------
// .harness/sessions/<date>.tsv: ts, kind, run, what, result, detail. Read only by /retro.
export function logEvent(r, kind, what, result = '', detail = '', run = '') {
  try {
    const ts = new Date().toISOString();
    const f = H(r, 'sessions', `${ts.slice(0, 10)}.tsv`);
    fs.mkdirSync(path.dirname(f), { recursive: true });
    if (!fs.existsSync(f)) fs.writeFileSync(f, 'ts\tkind\trun\twhat\tresult\tdetail\n');
    fs.appendFileSync(f, [ts, kind, run, what, result, detail].map(x => redact(x ?? '').replace(/[\t\r\n]+/g, ' ').slice(0, 300)).join('\t') + '\n');
  } catch {}
}
export function logHit(r, rule, detail = '') {
  try { fs.mkdirSync(H(r), { recursive: true }); fs.appendFileSync(H(r, 'hits.jsonl'), JSON.stringify({ ts: new Date().toISOString(), rule, detail: redact(detail) }) + '\n'); } catch {}
  logEvent(r, 'rule', rule, 'fired', detail);
}

// ---------- features, runs, lock ----------
export function frozenIndex(r, state) {
  const idx = {}; // path -> { feature, sha }; sha null = the file must not exist
  for (const [fid, f] of Object.entries(state.features || {})) {
    if (!['frozen', 'verified', 'accepted', 'invalid'].includes(f.state) || !f.baseline_id) continue;
    const b = loadBaseline(r, f.baseline_id);
    if (!b) throw new TamperError(`baseline ${f.baseline_id} is missing. Restore .harness/ from a backup, or reopen red for ${fid}`);
    for (const [p, sha] of Object.entries(b.files)) idx[p] = { feature: fid, sha };
  }
  return idx;
}
export const isWorker = input => Boolean(input.agent_id);
export const activePacket = (r, state) => state.active_run ? readSealed(H(r, 'briefs', state.active_run.run_id + '.json'), null) : null;

export function lockInfo(r, cfg = {}) {
  const lock = readJSON(H(r, 'run.lock'), null);
  if (!lock) return null;
  const age = (Date.now() - lock.ts) / 60e3;
  // Never started (you declined the prompt, or the spawn failed): free it sooner.
  return { ...lock, stale: age >= (lock.agent_id ? cfg.lock_stale_min || 30 : cfg.lock_spawn_min || 3) };
}
export function reclaimLock(r, state, lock) {
  const f = state.features[lock.feature];
  if (f && f.state === 'red-running' && !f.reopen) { f.history.push({ ts: new Date().toISOString(), from: f.state, to: 'draft', note: `crash recovery ${lock.run_id}` }); f.state = 'draft'; }
  if (state.active_run?.run_id === lock.run_id) state.active_run = null;
  try { fs.unlinkSync(H(r, 'run.lock')); } catch {}
  saveState(r, state);
  logHit(r, 'R-lock-stale', lock.run_id);
}

export const NEXT = {
  draft: f => `brief ${f} test-writer`, 'red-running': f => `record-red ${f} (after the test-writer returns)`, 'red-recorded': f => `freeze ${f}`,
  frozen: f => `brief ${f} feature-dev, commit, then verify ${f}`, verified: f => `brief ${f} verifier (audit), then the human runs accept ${f}`, accepted: () => 'nothing; next feature', invalid: f => `restore ${f}`,
};

// ---------- harness CLI detection ----------
// Trusted only when it is the whole command: no chaining, pipes, redirects or substitution around it.
export function parseCli(cmd, r) {
  const m = String(cmd).trim().match(/^node\s+("([^"$`]+)"|"?\$\{?CLAUDE_PROJECT_DIR\}?\/\.claude\/harness\/harness\.mjs"?|[^\s"'$`;&|<>()]+)(\s[\s\S]*)?$/);
  if (!m) return null;
  const file = /CLAUDE_PROJECT_DIR/.test(m[1]) ? '.claude/harness/harness.mjs' : rel(r, m[2] || m[1]);
  if (file !== '.claude/harness/harness.mjs') return null;
  const args = m[3] || '';
  if (/"[^"]*(`|\$\()[^"]*"/.test(args)) return null;
  const bare = args.replace(/'[^']*'/g, "''").replace(/"(\\.|[^"\\])*"/g, '""');
  if (/[;&|`<>\n(){}\\$]/.test(bare)) return null;
  return { sub: args.trim().split(/\s+/)[0] || '' };
}
