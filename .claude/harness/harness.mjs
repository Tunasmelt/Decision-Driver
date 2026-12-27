#!/usr/bin/env node
// Solo Harness CLI. The only writer of .harness/state.json, status.json, baselines/ and briefs/.
// Usage: node .claude/harness/harness.mjs <command> [FEAT-NNN] [flags]
import fs from 'node:fs';
import path from 'node:path';
import { spawnSync } from 'node:child_process';
import { root, loadConfig, hasConfig, H, readJSON, readSealed, writeSealed, loadState, saveState, loadBaseline, sha256File, sha256, git, dirtyFiles, matchAny, isGuarded, lockInfo, reclaimLock, logEvent, NEXT } from '../hooks/lib.mjs';
import { listFeatures, parseFeature, featurePath, mappedIds, reviewOnly, components, idsInName, contract } from './features.mjs';

const r = root();
const [cmd, fid, ...rest] = process.argv.slice(2);
const flag = n => { const i = rest.indexOf('--' + n); return i < 0 ? undefined : (rest[i + 1] && !rest[i + 1].startsWith('--') ? rest[i + 1] : true); };
const say = (ok, msg, extra) => {
  if (!['status', 'analyze'].includes(cmd)) logEvent(r, 'cli', `${cmd} ${fid || ''}`.trim(), ok ? 'ok' : 'refused', [msg, ...(extra?.problems || extra?.errors || [])].join('; '));
  console.log(JSON.stringify({ ok, cmd, feature: fid, msg, ...extra }, null, 1));
  process.exit(ok ? 0 : 1);
};
process.on('uncaughtException', e => say(false, e.message));
const COMMANDS = ['analyze', 'brief', 'record-red', 'freeze', 'verify', 'regress', 'reopen-red', 'restore', 'accept', 'status', 'retro', 'unlock', 'repair'];
if (!COMMANDS.includes(cmd)) say(false, `unknown command ${cmd}. Commands: ${COMMANDS.join(', ')}`);
if (!hasConfig(r)) say(false, '.claude/harness.config.json is missing. Run install.mjs with --stack python|node');
const cfg = loadConfig(r);
const PARSER_VERSION = 'junit-v1';
const CLOSEOUT = [...new Set(['docs/CHANGELOG.md', 'docs/HANDOFF.md', 'docs/PHASES.md', 'docs/DECISIONS.md', 'docs/CODING_STANDARDS.md', 'docs/reviews/**', '.loop.json', ...(cfg.closeout_paths || [])])];

// ---------- features and state ----------
const isFeat = id => /^FEAT-\d{3}$/.test(id || '');
function getFeature(id) {
  if (!isFeat(id)) say(false, `expected a feature like FEAT-001, got "${id ?? ''}"`);
  if (!fs.existsSync(featurePath(r, id))) say(false, `docs/features/${id}.md is not on this branch (${git(r, ['branch', '--show-current']) || 'detached'})`);
  return parseFeature(r, id);
}
function feat(state, id) { return state.features[id] ||= { state: 'draft', baseline_id: null, history: [] }; }
function transition(state, id, to, note) {
  const f = feat(state, id);
  f.history.push({ ts: new Date().toISOString(), from: f.state, to, note });
  f.state = to;
}

// ---------- analyze ----------
const placeholder = t => /<[A-Za-z][^<>]*>/.test(t || '');
function analyze() {
  const errors = [];
  const spec = path.join(r, 'docs', 'SPEC.md');
  if (!fs.existsSync(spec)) errors.push('docs/SPEC.md missing');
  else {
    const sec = (fs.readFileSync(spec, 'utf8').split(/^## Terminology\s*$/m)[1] || '').split(/^## /m)[0];
    const terms = sec.split('\n').filter(l => /^\|\s*[^|\s-][^|]*\|/.test(l) && !/^\|\s*Term\s*\|/i.test(l) && !/<[^>]+>/.test(l));
    if (!terms.length) errors.push('docs/SPEC.md: Terminology section missing or empty (one row per project term)');
  }
  const comps = new Set(components(r));
  const seen = new Map();
  const all = listFeatures(r);
  if (!all.length) errors.push('docs/features: no FEAT-NNN.md files');
  for (const f of all) {
    const e = m => errors.push(`${f.id}: ${m}`);
    for (const id of [...f.reqs, ...f.acceptance, ...f.edge_cases, ...f.issues].map(x => x.id)) {
      const key = id.startsWith('REQ') ? id : `${f.id}/${id}`; // EC and ISS are per feature
      if (seen.has(key)) e(`duplicate id ${id}${seen.get(key) === f.id ? '' : ` (also in ${seen.get(key)})`}`); else seen.set(key, f.id);
    }
    if (!f.reqs.length) e('no REQs');
    for (const m of f.malformed) e(`can't read this line, expected "- ID: text": ${m}`);
    for (const x of [...f.reqs, ...f.acceptance, ...f.edge_cases, ...f.issues]) if (/^\W*<[^<>]+>\W*(\[review\])?\W*$/.test(x.text)) e(`${x.id} still has template text`);
    for (const q of f.reqs) {
      if (!comps.has(q.comp)) e(`${q.id} maps to unknown component ${q.comp}`);
      if (!f.acceptance.some(a => a.id.startsWith(q.id + '.'))) e(`${q.id} has no acceptance line`);
    }
    for (const a of f.acceptance) if (!f.reqs.some(q => a.id.startsWith(q.id + '.'))) e(`acceptance ${a.id} has no REQ`);
    if (!f.paths.length) e('no Paths');
    for (const p of f.paths) {
      if (placeholder(p.path) || p.path.startsWith('<')) { e(`path "${p.path}" is still template text`); continue; }
      if (!p.planned && !fs.existsSync(path.join(r, p.path))) e(`path ${p.path} missing (mark it "(planned)" if it will be created)`);
      if (isGuarded(p.path, cfg)) e(`path ${p.path} is guarded, so no worker can change it`);
    }
    if (mappedIds(f).length && !f.paths.some(p => matchAny(p.path, ACC()))) e(`no acceptance test file in Paths (expected something under ${ACC().join(', ')})`);
    for (const q of f.open) { const hit = f.acceptance.find(a => q.includes(a.id)); if (hit) e(`open question touches ${hit.id}: ${q}`); }
  }
  return errors;
}

// ---------- runner ----------
// Only acceptance tests are locked. Unit tests stay editable but must be green at verify.
const ACC = () => cfg.test.acceptance_globs || cfg.test.test_globs;
const testFiles = f => f.paths.map(p => p.path).filter(p => matchAny(p, ACC()) && fs.existsSync(path.join(r, p)));
// Extras (test config, shared fixtures) are recorded even when absent: adding one later could neuter the locked tests.
const frozenFiles = f => [...new Set([...testFiles(f), ...(cfg.test.frozen_extra || [])])].sort();

function decode(s) { return s.replace(/&lt;/g, '<').replace(/&gt;/g, '>').replace(/&quot;/g, '"').replace(/&apos;/g, "'").replace(/&amp;/g, '&'); }

function parseJunit(xml) {
  const cases = [];
  const re = /<testcase\b([^>]*?)(\/>|>([\s\S]*?)<\/testcase>)/g;
  let m;
  while ((m = re.exec(xml))) {
    const attrs = {};
    for (const a of m[1].matchAll(/(\w+)="([^"]*)"/g)) attrs[a[1]] = decode(a[2]);
    const body = m[3] || '';
    let outcome = 'pass', detail = '';
    const fail = body.match(/<failure\b([^>]*?)\/?>([\s\S]*?)(<\/failure>|$)/);
    const err = body.match(/<error\b([^>]*?)\/?>([\s\S]*?)(<\/error>|$)/);
    // Reason = the element's type + message attributes only (never the traceback body, which quotes source lines).
    const why = (mm) => { const at = {}; for (const a of mm[1].matchAll(/(\w+)="([^"]*)"/g)) at[a[1]] = decode(a[2]); return `type=${at.type || ''} message=${at.message || decode(mm[2]).split('\n')[0]}`.slice(0, 400); };
    if (/<skipped\b/.test(body)) outcome = 'skipped';
    else if (err) { outcome = 'error'; detail = why(err); }
    else if (fail) { outcome = 'failure'; detail = why(fail); }
    cases.push({ key: `${attrs.classname || ''}::${attrs.name || ''}`, name: attrs.name || '', outcome, detail });
  }
  return cases;
}

function runTests(f, runId, unit = false) {
  const outDir = H(r, 'out', runId);
  fs.mkdirSync(outDir, { recursive: true });
  const junit = path.join(outDir, unit ? 'junit-unit.xml' : 'junit.xml');
  try { fs.unlinkSync(junit); } catch {}
  const files = unit ? (cfg.test.unit_paths || []).filter(p => fs.existsSync(path.join(r, p))) : testFiles(f);
  // With no files most runners would run the whole suite and "pass".
  if (!files.length) return { cases: [], junitFound: false, meta: { exit: null, error: 'no test files to run', files } };
  const argv = (unit ? cfg.test.unit_command || cfg.test.command : cfg.test.command).flatMap(a => a === '{tests}' ? files : [a.replace('{junit}', junit)]);
  const env = {};
  for (const k of cfg.test.env_allow || []) if (process.env[k] !== undefined) env[k] = process.env[k];
  Object.assign(env, cfg.test.env_set || {});
  const res = spawnSync(argv[0], argv.slice(1), { cwd: path.join(r, cfg.test.cwd || '.'), env, encoding: 'utf8', timeout: (cfg.test.timeout_s || 300) * 1000, maxBuffer: 1e8 });
  const log = path.join(outDir, unit ? 'stdout-unit.txt' : 'stdout.txt');
  fs.writeFileSync(log, `${res.stdout || ''}\n--- stderr ---\n${res.stderr || ''}`);
  const cases = parseJunit(fs.existsSync(junit) ? fs.readFileSync(junit, 'utf8') : '');
  const probe = cfg.test.runtime_probe;
  const meta = {
    command: argv.join(' '), cwd: cfg.test.cwd || '.', exit: res.status, ran_at: new Date().toISOString(),
    ...(res.error ? { error: res.error.code === 'ETIMEDOUT' ? `timed out after ${cfg.test.timeout_s || 300}s` : res.error.message } : {}),
    lockfile_hash: (cfg.test.lockfiles || []).map(l => sha256File(path.join(r, l)) || 'absent').join(','),
    runtime: probe ? (spawnSync(probe[0], probe.slice(1), { encoding: 'utf8' }).stdout || '').trim() : process.version,
    parser: PARSER_VERSION, junit: path.relative(r, junit), log: path.relative(r, log), files,
  };
  return { cases, meta, junitFound: fs.existsSync(junit) };
}
const failed = c => c.outcome === 'failure' || c.outcome === 'error';
const count = cases => ({ passed: cases.filter(c => c.outcome === 'pass').length, failed: cases.filter(failed).length, skipped: cases.filter(c => c.outcome === 'skipped').length });

function hasUnitTests() {
  const walk = d => { try { return fs.readdirSync(path.join(r, d), { withFileTypes: true }).some(e => e.isDirectory() ? !/^(__pycache__|\.)/.test(e.name) && walk(`${d}/${e.name}`) : !/^(\.|__init__\.py$|conftest\.py$)/.test(e.name)); } catch { return false; } };
  return (cfg.test.unit_paths || []).some(p => walk(p) || (fs.existsSync(path.join(r, p)) && fs.statSync(path.join(r, p)).isFile()));
}
function runUnit(f, runId) {
  if (!hasUnitTests()) return { ran: false, ok: true };
  const u = runTests(f, runId, true);
  return { ran: true, ok: u.junitFound && u.meta.exit === 0 && u.cases.length > 0 && !u.cases.some(failed), ...count(u.cases), exit: u.meta.exit, command: u.meta.command, log: u.meta.log };
}

function idCoverage(f, cases) {
  const byId = {};
  for (const id of mappedIds(f)) byId[id] = [];
  for (const c of cases) for (const id of idsInName(c.name)) if (byId[id]) byId[id].push(c);
  return byId;
}

// ---------- hashes ----------
const hashFiles = files => Object.fromEntries(files.map(p => [p, sha256File(path.join(r, p))]));
const frozenHash = map => sha256(Object.entries(map).sort().map(([p, s]) => `${p}:${s}`).join('\n'));
// Code that a pass vouches for: HEAD minus bookkeeping docs. A feature's own file is compared separately (feature_rev).
const contentHash = () => sha256(git(r, ['ls-tree', '-r', '-z', 'HEAD'], { raw: true }).split('\0').filter(Boolean).filter(l => !matchAny(l.split('\t')[1], [...CLOSEOUT, 'docs/features/**'])).join('\n'));
const uncommitted = () => dirtyFiles(r).filter(p => !matchAny(p, CLOSEOUT));
const featureRev = id => git(r, ['rev-parse', `HEAD:docs/features/${id}.md`]);

const loadStatus = () => readSealed(H(r, 'status.json'), {});
function saveStatus(s) { writeSealed(H(r, 'status.json'), s); writeSealed(H(r, 'backup', 'status.json'), s); }

function freshness(id, st) {
  if (!st) return { fresh: false, why: 'never verified' };
  if (!st.green) return { fresh: false, why: 'last verify was not green' };
  if (st.verified_content_hash !== contentHash()) return { fresh: false, why: 'code changed since verify. Run regress' };
  if (st.feature_rev !== featureRev(id)) return { fresh: false, why: 'feature file changed since verify' };
  const d = uncommitted();
  if (d.length) return { fresh: false, why: `uncommitted changes: ${d.slice(0, 5).join(', ')}` };
  return { fresh: true };
}

// ---------- repair and unlock: run before state is loaded, because state may be what's broken ----------
if (cmd === 'repair') {
  const done = [];
  const fix = (file, backup) => {
    if (!fs.existsSync(file) && !fs.existsSync(backup)) return;
    try { if (fs.existsSync(file)) { readSealed(file); return; } } catch {}
    const raw = readJSON(file, null);
    let b = null; try { b = readSealed(backup, null); } catch {}
    if (b) { writeSealed(file, b); done.push(`${path.basename(file)} restored from backup`); }
    else if (raw && !('_seal' in raw)) { writeSealed(file, raw); done.push(`${path.basename(file)} adopted from an older harness version`); }
    else say(false, `${path.basename(file)} is damaged and has no good backup. Move .harness/ aside and start its features again from brief test-writer`);
  };
  fix(H(r, 'state.json'), H(r, 'backup', 'state.json'));
  fix(H(r, 'status.json'), H(r, 'backup', 'status.json'));
  const bd = H(r, 'baselines');
  for (const id of fs.existsSync(bd) ? fs.readdirSync(bd) : []) fix(path.join(bd, id, 'baseline.json'), H(r, 'backup', `${id}.json`));
  say(true, done.length ? 'repaired' : 'nothing to repair', { done });
}

const state = loadState(r);
if (cmd === 'unlock') {
  const l = lockInfo(r, cfg);
  if (!l) say(true, 'no lock to remove');
  reclaimLock(r, state, l);
  say(true, `lock of ${l.run_id} removed`);
}
function noWorker() {
  const l = lockInfo(r, cfg);
  if (l && !l.stale) say(false, `worker ${l.run_id} is still running. Wait for it, or if it is dead: unlock`);
  if (l) reclaimLock(r, state, l);
  if (state.active_run?.role === 'retro') say(false, 'a retro is open; run "retro done" first');
}

// ---------- commands ----------
if (cmd === 'analyze') {
  const errors = analyze();
  say(!errors.length, errors.length ? 'analyze failed' : 'analyze clean', { errors });
}

if (cmd === 'brief') {
  const role = rest[0];
  const goal = rest.slice(1).join(' ');
  const READER = { tools: ['Read', 'Grep', 'Glob', 'Write'], evidence: ['answer.md'] };
  const conf = cfg.roles?.[role] || (role === 'reader' ? READER : null);
  if (!conf) say(false, `unknown role "${role ?? ''}". Roles: ${[...new Set([...Object.keys(cfg.roles || {}), 'reader'])].join(', ')}`);
  noWorker();
  const reader = role === 'reader';
  if (reader && !goal) say(false, 'a reader needs a question: brief PROJECT reader "<question>"');
  if (reader && fid !== 'PROJECT' && !isFeat(fid)) say(false, 'use: brief PROJECT reader "<question>"');
  const f = reader && fid === 'PROJECT' ? null : getFeature(fid);
  if (!reader) {
    const errs = analyze().filter(e => e.startsWith(fid + ':') || e.startsWith('docs/SPEC.md'));
    if (errs.length) say(false, 'analyze failed for this feature', { errors: errs });
  }
  const fs_ = f && !reader ? feat(state, fid) : null;
  // Findings on a verified feature go back to feature-dev; the next verify decides again.
  const need = { 'test-writer': ['draft', 'red-running', 'red-recorded'], 'feature-dev': ['frozen', 'verified'], debugger: ['red-running', 'frozen', 'verified', 'accepted', 'invalid'], verifier: ['frozen', 'verified', 'accepted'] }[role];
  if (fs_ && need && !need.includes(fs_.state)) say(false, `role ${role} needs state ${need.join('|')}, ${fid} is ${fs_.state}. Next: ${NEXT[fs_.state](fid)}`);
  const n = String((state.runs = (state.runs || 0) + 1)).padStart(3, '0');
  const runId = `${fid}-${role}-${n}`;
  const paths = f ? f.paths : [];
  const isAcc = p => matchAny(p, ACC());
  // A new module needs a stub, or the first red could only fail on a bad import. A stub with real behaviour is caught: its test would pass at red.
  const stubs = role === 'test-writer' ? paths.filter(p => p.planned && !isAcc(p.path) && (!fs.existsSync(path.join(r, p.path)) || !fs_.baseline_id)).map(p => p.path) : [];
  const allowed = role === 'test-writer' ? [...paths.map(p => p.path).filter(isAcc), ...stubs]
    : role === 'feature-dev' ? [...paths.map(p => p.path).filter(p => !isAcc(p)), ...(cfg.test.unit_globs || [])] : [];
  if (['test-writer', 'feature-dev'].includes(role) && !allowed.length) say(false, 'no files this role may change: check Paths');
  const packet = {
    run_id: runId, role, goal: goal || `${role} for ${fid}`,
    ...(f ? { feature: { id: fid, file: `docs/features/${fid}.md`, rev: git(r, ['hash-object', featurePath(r, fid)]) }, reqs: f.reqs, acceptance: f.acceptance, edge_cases: f.edge_cases, issues: f.issues } : {}),
    allowed_paths: [...allowed, `.harness/out/${runId}/**`], ...(stubs.length ? { stub_paths: stubs } : {}),
    allowed_tools: conf.tools, role_skill: `.claude/skills/role-${role}/SKILL.md`,
    evidence_required: conf.evidence || [], return_schema: 'return.v1', out_dir: `.harness/out/${runId}/`,
  };
  const bytes = Buffer.byteLength(JSON.stringify(packet));
  if (bytes > (cfg.packet_max_bytes || 6144)) say(false, `packet is ${bytes} B, cap ${cfg.packet_max_bytes || 6144}. Split the feature or shorten its lines`);
  fs.mkdirSync(H(r, 'out', runId), { recursive: true });
  writeSealed(H(r, 'briefs', runId + '.json'), packet);
  if (fs_) {
    if (role === 'test-writer' && fs_.state !== 'red-running') { transition(state, fid, 'red-running', 'brief test-writer'); delete fs_.candidate; }
    else fs_.history.push({ ts: new Date().toISOString(), note: `brief ${role}` });
  }
  state.active_run = { run_id: runId, feature: f ? fid : null, role, status: 'briefed', agent_id: null, ts: new Date().toISOString() };
  saveState(r, state);
  say(true, 'packet written', { run_id: runId, bytes, path: `.harness/briefs/${runId}.json` });
}

if (cmd === 'record-red') {
  noWorker();
  const f = getFeature(fid);
  const fs_ = feat(state, fid);
  if (!['red-running', 'red-recorded'].includes(fs_.state)) say(false, `record-red needs red-running, ${fid} is ${fs_.state}. Next: ${NEXT[fs_.state](fid)}`);
  const { cases, meta, junitFound } = runTests(f, `${fid}-red-${Date.now()}`);
  if (!junitFound) say(false, `the test run gave no report: ${meta.error || `exit ${meta.exit}, see ${meta.log}`}`, { meta });
  const prev = fs_.baseline_id ? loadBaseline(r, fs_.baseline_id) : null;
  const prevKeys = new Set(prev ? prev.tests.map(t => t.key) : []);
  const broken = new Set(fs_.reopen?.broken || []);
  const dropped = new Set(fs_.reopen?.drop || []);
  const problems = [];
  for (const [id, cs] of Object.entries(idCoverage(f, cases))) if (!cs.length) problems.push(`no test mapped to ${id}`);
  const tests = cases.map(c => ({ key: c.key, ids: idsInName(c.name), outcome: c.outcome, set: prevKeys.has(c.key) ? 'carried' : 'new', detail: c.detail }));
  const invalidRe = new RegExp(cfg.test.invalid_red_pattern);
  for (const t of tests) {
    if (!t.ids.length) problems.push(`test ${t.key} has no ID in its name, so it traces to nothing`);
    if (t.outcome === 'skipped') problems.push(`${t.key} skipped`);
    if (t.outcome === 'error') problems.push(`${t.key} errored (not a valid red): ${t.detail.slice(0, 120)}`);
    if (t.set === 'new') {
      if (t.outcome === 'pass') problems.push(`new test ${t.key} passes at red`);
      if (t.outcome === 'failure' && invalidRe.test(t.detail)) problems.push(`new test ${t.key} failed on a test-authoring error, not on behavior: ${t.detail.slice(0, 120)}`);
    } else if (t.outcome !== 'pass' && !t.ids.some(i => broken.has(i))) problems.push(`carried test ${t.key} fails and is not listed as broken by the reopen`);
  }
  // A test that was locked before must not quietly disappear.
  for (const t of prev?.tests || []) if (!cases.some(c => c.key === t.key) && !t.ids.some(i => dropped.has(i))) problems.push(`locked test ${t.key} is gone. If that is intended, reopen with --drop ${t.ids.join(',')}`);
  if (!cases.length) problems.push('no tests executed');
  if (problems.length) say(false, 'red not valid', { problems, log: meta.log });
  const files = hashFiles(frozenFiles(f));
  const baselineId = `${fid}-b${fs_.history.filter(h => h.to === 'red-recorded').length + 1}`;
  const b = { baseline_id: baselineId, feature: fid, contract_hash: sha256(contract(f)), created: meta.ran_at, tests, files, frozen_hash: frozenHash(files), meta, review: 'failure reason: review' };
  writeSealed(H(r, 'baselines', baselineId, 'baseline.json'), b);
  writeSealed(H(r, 'backup', `${baselineId}.json`), b);
  fs_.candidate = baselineId;
  transition(state, fid, 'red-recorded', `baseline candidate ${baselineId}`);
  saveState(r, state);
  say(true, 'red recorded', { baseline: baselineId, new: tests.filter(t => t.set === 'new').length, carried: tests.filter(t => t.set === 'carried').length, check_yourself: tests.filter(t => t.set === 'new').map(t => `${t.ids.join(',')}: ${t.detail.slice(0, 120)}`) });
}

if (cmd === 'freeze') {
  noWorker();
  const f = getFeature(fid);
  const fs_ = feat(state, fid);
  if (fs_.state !== 'red-recorded') say(false, `freeze needs red-recorded, ${fid} is ${fs_.state}. Next: ${NEXT[fs_.state](fid)}`);
  const b = loadBaseline(r, fs_.candidate);
  if (frozenHash(hashFiles(Object.keys(b.files))) !== b.frozen_hash || b.contract_hash !== sha256(contract(f))) say(false, 'tests or acceptance lines changed since record-red; run record-red again');
  const snap = H(r, 'baselines', b.baseline_id, 'snapshot');
  for (const [p, sha] of Object.entries(b.files)) {
    if (sha === null) continue;
    fs.mkdirSync(path.dirname(path.join(snap, p)), { recursive: true });
    fs.copyFileSync(path.join(r, p), path.join(snap, p));
    if (cfg.freeze_chmod) fs.chmodSync(path.join(r, p), 0o444);
  }
  fs_.baseline_id = b.baseline_id; delete fs_.candidate; delete fs_.reopen;
  transition(state, fid, 'frozen', `frozen ${b.baseline_id}`);
  saveState(r, state);
  say(true, 'frozen', { baseline: b.baseline_id, files: Object.keys(b.files).filter(p => b.files[p]), must_stay_absent: Object.keys(b.files).filter(p => !b.files[p]) });
}

// One verification. Returns a result; writes status and state, never exits.
function verifyFeature(id, unitCache) {
  const f = getFeature(id);
  const fs_ = feat(state, id);
  const b = loadBaseline(r, fs_.baseline_id);
  const now = hashFiles(Object.keys(b.files));
  if (frozenHash(now) !== b.frozen_hash) {
    if (fs_.state !== 'invalid') { fs_.prev_state = fs_.state; transition(state, id, 'invalid', 'verify found a changed locked test'); saveState(r, state); }
    return { green: false, msg: 'a locked test changed: feature is invalid, no evidence written', changed: Object.keys(now).filter(p => now[p] !== b.files[p]) };
  }
  if (b.contract_hash !== sha256(contract(f))) return { green: false, msg: 'acceptance lines, edge cases or issues changed since the freeze, so the locked tests no longer match them. Use reopen-red, or put the lines back' };
  const { cases, meta, junitFound } = runTests(f, `${id}-verify-${Date.now()}`);
  const counts = count(cases);
  const results = {};
  for (const [k, cs] of Object.entries(idCoverage(f, cases))) results[k] = !cs.length ? 'missing' : cs.every(c => c.outcome === 'pass') ? 'pass' : 'fail';
  const missing_tests = b.tests.map(t => t.key).filter(k => !cases.some(c => c.key === k));
  const unit = (unitCache.v ||= runUnit(f, `${id}-verify-${Date.now()}`));
  const green = Boolean(unit.ok && junitFound && meta.exit === 0 && cases.length && !counts.failed && !counts.skipped && !missing_tests.length && Object.values(results).every(v => v === 'pass'));
  const status = loadStatus();
  status[id] = {
    feature_rev: featureRev(id), baseline_id: b.baseline_id, frozen_hash: b.frozen_hash, source_commit: git(r, ['rev-parse', 'HEAD']), verified_content_hash: contentHash(),
    env: { lockfile_hash: meta.lockfile_hash, runtime: meta.runtime, parser: meta.parser }, command: meta.command, exit: meta.exit, ran_at: meta.ran_at,
    results, counts, unit, green, missing_tests, review_only: reviewOnly(f), artifact: meta.junit, ...(meta.error ? { error: meta.error } : {}),
  };
  saveStatus(status);
  if (green && fs_.state === 'frozen') transition(state, id, 'verified', `verified at ${status[id].source_commit.slice(0, 7)}`);
  if (!green && fs_.state !== 'frozen') transition(state, id, 'frozen', 'was passing, now fails (regression)');
  saveState(r, state);
  return { green, msg: green ? 'verified' : meta.error ? `not green: ${meta.error}` : 'not green', results, counts, unit, missing_tests, log: meta.log, state: fs_.state };
}
function needClean() {
  const d = uncommitted();
  if (d.length) say(false, 'commit first: a pass has to point at a committed version', { uncommitted: d.slice(0, 20) });
}

if (cmd === 'verify') {
  noWorker();
  getFeature(fid);
  const fs_ = feat(state, fid);
  if (!['frozen', 'verified', 'accepted'].includes(fs_.state)) say(false, `verify needs a frozen feature, ${fid} is ${fs_.state}. Next: ${NEXT[fs_.state](fid)}`);
  // Hash check first, so tampering is reported even on a dirty tree.
  const b = loadBaseline(r, fs_.baseline_id);
  if (frozenHash(hashFiles(Object.keys(b.files))) === b.frozen_hash) needClean();
  const { green, msg, ...x } = verifyFeature(fid, {});
  const others = Object.entries(state.features).filter(([k, v]) => k !== fid && ['verified', 'accepted'].includes(v.state)).map(([k]) => k);
  say(green, msg, { ...x, ...(green && others.length ? { next: `regress (re-checks ${others.join(', ')} against this code)` } : {}) });
}

if (cmd === 'regress') {
  noWorker(); needClean();
  const ids = Object.entries(state.features).filter(([, v]) => ['verified', 'accepted'].includes(v.state)).map(([k]) => k).sort();
  if (!ids.length) say(true, 'nothing verified yet');
  const cache = {};
  const rows = ids.map(id => {
    if (!fs.existsSync(featurePath(r, id))) return { feature: id, green: false, msg: 'not on this branch, skipped', skipped: true };
    const v = verifyFeature(id, cache);
    return { feature: id, green: v.green, msg: v.msg, state: feat(state, id).state, failing: Object.entries(v.results || {}).filter(([, x]) => x !== 'pass').map(([k]) => k), unit_ok: v.unit?.ok };
  });
  const bad = rows.filter(x => !x.green && !x.skipped);
  say(!bad.length, bad.length ? `regression in ${bad.map(x => x.feature).join(', ')}` : 'all still green', { rows });
}

if (cmd === 'reopen-red') {
  noWorker();
  const f = getFeature(fid);
  const fs_ = feat(state, fid);
  const amend = ['red-running', 'red-recorded'].includes(fs_.state) && fs_.reopen;
  if (!amend && !['frozen', 'verified', 'accepted'].includes(fs_.state)) say(false, `reopen needs frozen|verified|accepted (or an open reopen to amend), ${fid} is ${fs_.state}`);
  const iss = flag('iss'), reason = flag('reason');
  if (!iss || iss === true || !reason || reason === true) say(false, 'reopen needs --iss ISS-NNN --reason "<text>"');
  if (!f.issues.some(i => i.id === iss)) say(false, `${iss} is not listed under Issues in docs/features/${fid}.md. Add "- ${iss}: <symptom>" first`);
  if (flag('confirm') !== true) say(false, 'reopen needs --confirm (the human said yes)');
  const list = n => (flag(n) && flag(n) !== true) ? String(flag(n)).split(',').map(s => s.trim()) : [];
  fs_.reopen = { iss, reason, broken: list('broken'), drop: list('drop'), ts: new Date().toISOString() };
  if (amend) fs_.history.push({ ts: new Date().toISOString(), note: `reopen amended: broken=${fs_.reopen.broken.join(',')} drop=${fs_.reopen.drop.join(',')}` });
  else transition(state, fid, 'red-running', `reopen ${iss}: ${reason}`);
  saveState(r, state);
  const b = loadBaseline(r, fs_.baseline_id);
  if (cfg.freeze_chmod) for (const p of Object.keys(b.files)) try { fs.chmodSync(path.join(r, p), 0o644); } catch {}
  say(true, 'red reopened. To cancel and get the old tests back: restore', { baseline_active: fs_.baseline_id });
}

if (cmd === 'restore') {
  const l = lockInfo(r, cfg);
  if (l && l.stale) reclaimLock(r, state, l);
  if (!isFeat(fid)) getFeature(fid);
  const fs_ = feat(state, fid);
  const cancel = ['red-running', 'red-recorded'].includes(fs_.state) && fs_.reopen && fs_.baseline_id;
  if (fs_.state !== 'invalid' && !cancel) say(false, `nothing to restore: ${fid} is ${fs_.state}`);
  const b = loadBaseline(r, fs_.baseline_id);
  const snap = H(r, 'baselines', b.baseline_id, 'snapshot');
  for (const [p, sha] of Object.entries(b.files)) {
    const dst = path.join(r, p);
    if (sha === null) { fs.rmSync(dst, { force: true }); continue; }
    fs.mkdirSync(path.dirname(dst), { recursive: true });
    try { fs.chmodSync(dst, 0o644); } catch {}
    fs.copyFileSync(path.join(snap, p), dst);
    if (cfg.freeze_chmod) fs.chmodSync(dst, 0o444);
  }
  if (frozenHash(hashFiles(Object.keys(b.files))) !== b.frozen_hash) say(false, 'the saved copy does not match the locked hash. The snapshot was changed too: take the tests from git history, or reopen red');
  transition(state, fid, cancel ? 'frozen' : fs_.prev_state || 'frozen', cancel ? 'reopen cancelled' : 'restored from snapshot');
  delete fs_.prev_state; delete fs_.reopen; delete fs_.candidate;
  saveState(r, state);
  say(true, cancel ? 'reopen cancelled, locked tests are back' : 'restored', { state: fs_.state });
}

if (cmd === 'accept') {
  noWorker();
  getFeature(fid);
  const fs_ = feat(state, fid);
  if (fs_.state !== 'verified') say(false, `accept needs verified, ${fid} is ${fs_.state}. Next: ${NEXT[fs_.state](fid)}`);
  const st = loadStatus()[fid];
  const fresh = freshness(fid, st);
  if (!fresh.fresh) say(false, 'the last pass is out of date; verify again', fresh);
  const answers = {};
  for (const a of rest.filter(x => x.startsWith('--answer=')).map(x => x.slice(9))) { const [k, ...v] = a.split('='); answers[k] = v.join('=').trim(); }
  const missing = st.review_only.filter(id => !answers[id]);
  if (missing.length) say(false, 'these lines need your answer', { missing, usage: '--answer=REQ-001.c="text"' });
  fs_.review_answers = answers;
  transition(state, fid, 'accepted', 'accepted');
  saveState(r, state);
  say(true, 'accepted', { commit: st.source_commit });
}

if (cmd === 'retro') {
  if (fid === 'start') {
    noWorker();
    state.active_run = { run_id: `retro-${Date.now()}`, feature: null, role: 'retro', status: 'running', ts: new Date().toISOString() };
    saveState(r, state);
    say(true, 'retro open: .harness/sessions readable until "retro done"');
  }
  if (fid === 'done') {
    if (state.active_run?.role !== 'retro') say(false, 'no retro is open');
    state.active_run = null; saveState(r, state);
    say(true, 'retro closed');
  }
  say(false, 'usage: retro start | retro done');
}

if (cmd === 'status') {
  const status = loadStatus();
  const ids = [...new Set([...listFeatures(r).map(f => f.id), ...Object.keys(state.features)])].sort().filter(k => !fid || k === fid);
  const rows = ids.map(k => { const v = state.features[k] || { state: 'draft', baseline_id: null }; return { feature: k, state: v.state, baseline: v.baseline_id, ...freshness(k, status[k]), next: NEXT[v.state](k) }; });
  const l = lockInfo(r, cfg);
  say(true, 'status', { rows, active_run: state.active_run, lock: l ? { run_id: l.run_id, stale: l.stale } : false });
}
