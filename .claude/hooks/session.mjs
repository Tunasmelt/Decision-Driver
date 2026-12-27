// SessionStart / PreCompact / Stop / SessionEnd. Works from files and git, so it never blocks a session.
import fs from 'node:fs';
import path from 'node:path';
import { spawnSync } from 'node:child_process';
import { readInput, root, safeState, loadState, H, git, context, allow, logEvent, hasConfig, isSourceRepo, activePacket, dirtyFiles, NEXT } from './lib.mjs';

const input = readInput();
const r = root(input);
if (isSourceRepo(r)) allow();
const ev = input.hook_event_name;
const handoff = path.join(r, 'docs', 'HANDOFF.md');
const resume = H(r, 'resume.md');
const AUTO = /<!-- auto:start -->[\s\S]*<!-- auto:end -->/;

function summary() {
  const st = safeState(r);
  const feats = Object.entries(st.features).map(([k, v]) => `- ${k}: ${v.state}${v.baseline_id ? ` (baseline ${v.baseline_id})` : ''}. Next: ${NEXT[v.state]?.(k) || '-'}`);
  return { st, feats: feats.length ? feats : ['- none started'] };
}

if (ev === 'SessionStart') {
  logEvent(r, 'session', 'start', input.source || '');
  const parts = [];
  if (!hasConfig(r)) parts.push('WARNING: .claude/harness.config.json is missing. Code edits are refused until it exists. Run install.mjs with --stack python|node.');
  try { loadState(r); } catch (e) { parts.push(`WARNING: ${e.message}`); }
  if (input.source === 'compact' && fs.existsSync(resume)) {
    const t = fs.readFileSync(resume, 'utf8').split('\n').slice(0, 40).join('\n');
    fs.unlinkSync(resume);
    context('SessionStart', [...parts, `Resume note (written before compaction):\n${t}`].join('\n\n'));
  }
  if (fs.existsSync(handoff)) {
    // Auto block first, then the newest notes: a long file must not hide where things stand.
    const t = fs.readFileSync(handoff, 'utf8');
    const notes = t.replace(AUTO, '').split('\n').filter(l => l.trim() && !/^# /.test(l)).slice(-20).join('\n');
    parts.push([(t.match(AUTO) || [''])[0], notes].filter(Boolean).join('\n').slice(0, 4000));
  }
  const init = path.join(r, 'init.sh');
  if (fs.existsSync(init)) {
    const s = spawnSync('bash', [init], { cwd: r, encoding: 'utf8', timeout: 60e3 });
    parts.push(`Smoke (init.sh): ${s.status === 0 ? 'PASS' : `FAIL exit ${s.status}. Fix before feature work: ${`${s.stdout || ''}${s.stderr || ''}`.trim().split('\n').slice(-3).join(' | ').slice(0, 500)}`}`);
  }
  if (parts.length) context('SessionStart', parts.join('\n\n'));
}

if (ev === 'PreCompact') {
  const { st, feats } = summary();
  let goal = ''; try { goal = activePacket(r, st)?.goal || ''; } catch {}
  const dirty = dirtyFiles(r);
  fs.mkdirSync(H(r), { recursive: true });
  fs.writeFileSync(resume, [
    `# Resume note ${new Date().toISOString()}`,
    `Branch: ${git(r, ['branch', '--show-current'])}`,
    `Active run: ${st.active_run ? `${st.active_run.run_id} (${st.active_run.status})${goal ? `. Goal: ${goal}` : ''}` : 'none'}`,
    'Features:', ...feats,
    'Last commits:', ...git(r, ['log', '--oneline', '-3']).split('\n').map(l => `- ${l}`),
    `Uncommitted: ${dirty.length ? dirty.slice(0, 10).join(', ') : 'none'}`,
    'Check what is really verified with: node .claude/harness/harness.mjs status',
  ].join('\n'));
  logEvent(r, 'session', 'compact', input.trigger || '');
}

if (ev === 'Stop' && !input.stop_hook_active) {
  const { st, feats } = summary();
  const body = [
    `Branch: ${git(r, ['branch', '--show-current'])}`,
    'Last commits:', ...git(r, ['log', '--oneline', '-3']).split('\n').map(l => `- ${l}`),
    'Features:', ...feats,
    `Active run: ${st.active_run ? `${st.active_run.run_id} (${st.active_run.status})` : 'none'}`,
  ].join('\n');
  let t = fs.existsSync(handoff) ? fs.readFileSync(handoff, 'utf8') : '# Handoff\n';
  if (!(t.match(AUTO)?.[0] || '').includes(body)) { // unchanged state: leave the file alone
    const blk = `<!-- auto:start -->\nUpdated: ${new Date().toISOString()}\n${body}\n<!-- auto:end -->`;
    t = AUTO.test(t) ? t.replace(AUTO, () => blk) : `${t.trimEnd()}\n\n${blk}\n`;
    fs.mkdirSync(path.dirname(handoff), { recursive: true });
    fs.writeFileSync(handoff, t);
  }
}

if (ev === 'SessionEnd') logEvent(r, 'session', 'end', input.reason || '', input.session_id || '');
allow();
