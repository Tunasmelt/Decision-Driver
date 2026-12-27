// Worker lifecycle.
// PreToolUse Agent|Task: take run.lock or refuse (SubagentStart cannot refuse, so the lock lives here).
// PostToolUseFailure Agent|Task: a worker that never started gives the lock back.
// SubagentStart: hand over the packet. SubagentStop: check the return, then free the lock.
import fs from 'node:fs';
import path from 'node:path';
import { start, loadState, saveState, H, readJSON, writeJSON, deny, block, context, allow, logHit, logEvent, lockInfo, reclaimLock, activePacket, secretPatterns, isWorker } from './lib.mjs';

const { input, r, cfg } = start();
const ev = input.hook_event_name;
const lockFile = H(r, 'run.lock');
const state = loadState(r);
const run = state.active_run;
const cap = cfg.return_max_bytes || 2048;

if (ev === 'PreToolUse') {
  if (isWorker(input)) allow(); // scope.mjs refuses nested workers
  const lock = lockInfo(r, cfg);
  if (lock && !lock.stale) { logHit(r, 'R-lock', lock.run_id); deny(`[harness R-lock] worker ${lock.run_id} is still running. One worker at a time.`); }
  if (lock) reclaimLock(r, state, lock);
  if (!state.active_run || state.active_run.status !== 'briefed') { logHit(r, 'R-no-brief'); deny('[harness R-no-brief] no briefed packet is waiting. Run brief first. For a plain lookup: brief PROJECT reader "<question>".'); }
  writeJSON(lockFile, { run_id: run.run_id, feature: run.feature, ts: Date.now(), attempts: 0 });
  run.status = 'running'; saveState(r, state);
  logEvent(r, 'worker', run.role, 'spawned', '', run.run_id);
  allow();
}

if (ev === 'PostToolUseFailure') {
  const lock = readJSON(lockFile, null);
  if (lock && !lock.agent_id && !isWorker(input)) {
    fs.unlinkSync(lockFile);
    if (run?.run_id === lock.run_id) { run.status = 'briefed'; saveState(r, state); }
    logEvent(r, 'worker', run?.role, 'spawn failed', String(input.error || ''), lock.run_id);
  }
  allow();
}

if (ev === 'SubagentStart') {
  const lock = readJSON(lockFile, null);
  if (!run || run.status !== 'running' || !lock) allow();
  writeJSON(lockFile, { ...lock, agent_id: input.agent_id, ts: Date.now() });
  run.agent_id = input.agent_id; saveState(r, state);
  context('SubagentStart', `First, Read the role skill file named in role_skill. Your packet below is the whole bar for this run; add no checks or reviews beyond it. Finish with exactly one JSON object matching return.v1 and nothing else, max ${cap} bytes: {"run_id","status":"done|blocked|needs-red-reopen","summary" (max 3 sentences),"evidence":[{"kind","path"}],"files_changed":[],"issues_opened":[],"confidence":"hypothesis|red-green|run-checked"}. Put details in out_dir.\n${JSON.stringify(activePacket(r, state))}`);
}

if (ev === 'SubagentStop') {
  const lock = readJSON(lockFile, null);
  if (!lock || (lock.agent_id && input.agent_id && lock.agent_id !== input.agent_id)) allow();
  const msg = input.last_assistant_message || '';
  const problems = [];
  if (Buffer.byteLength(msg) > cap) problems.push(`return is ${Buffer.byteLength(msg)} B, cap ${cap}`);
  let ret = null;
  const m = msg.match(/\{[\s\S]*\}/);
  try { ret = m ? JSON.parse(m[0]) : null; } catch {}
  if (!ret) problems.push('no parseable return.v1 JSON');
  else {
    for (const k of ['run_id', 'status', 'summary', 'evidence', 'files_changed', 'confidence']) if (!(k in ret)) problems.push(`missing field ${k}`);
    if (ret.run_id && ret.run_id !== lock.run_id) problems.push(`run_id ${ret.run_id} != ${lock.run_id}`);
    if (ret.status && !['done', 'blocked', 'needs-red-reopen'].includes(ret.status)) problems.push(`bad status ${ret.status}`);
    if (ret.confidence && !['hypothesis', 'red-green', 'run-checked'].includes(ret.confidence)) problems.push(`bad confidence ${ret.confidence}`);
    if (typeof ret.summary === 'string' && ret.summary.split(/[.!?](\s|$)/).filter(s => s && s.trim()).length > 3) problems.push('summary over 3 sentences');
    const gone = (Array.isArray(ret.evidence) ? ret.evidence : []).map(e => e?.path).filter(p => p && !fs.existsSync(path.resolve(r, p)));
    if (gone.length) problems.push(`evidence file does not exist: ${gone.join(', ')}`);
  }
  for (const [n, re] of Object.entries(secretPatterns(cfg))) if (new RegExp(re).test(msg)) problems.push(`contains what looks like a key (${n})`);
  for (const f of cfg.return_forbidden || []) if (new RegExp(f).test(msg)) problems.push(`forbidden content /${f}/`);
  lock.attempts = (lock.attempts || 0) + 1;
  if (problems.length && lock.attempts < 3) {
    writeJSON(lockFile, { ...lock, ts: Date.now() });
    logHit(r, 'R-return', problems.join('; '));
    block(`[harness R-return] ${problems.join('; ')}. Write details to .harness/out/${lock.run_id}/ and reply with one return.v1 JSON object only.`);
  }
  writeJSON(H(r, 'out', lock.run_id, 'return.json'), { valid: !problems.length, problems, attempts: lock.attempts, raw_bytes: Buffer.byteLength(msg), ret: problems.length ? null : ret });
  if (problems.length) fs.writeFileSync(H(r, 'out', lock.run_id, 'raw-return.txt'), msg);
  fs.unlinkSync(lockFile);
  if (run) { run.status = problems.length ? 'failed-return' : 'returned'; saveState(r, state); }
  logEvent(r, 'worker', run?.role, problems.length ? 'bad return' : ret.status, problems.join('; ') || ret.summary, lock.run_id);
}
allow();
