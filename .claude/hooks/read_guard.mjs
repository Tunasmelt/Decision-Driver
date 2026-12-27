// PreToolUse Read|Grep|Glob: secrets, session logs, other workers' folders, and very large files in the main chat.
import fs from 'node:fs';
import path from 'node:path';
import { start, loadState, activePacket, rel, deny, allow, logHit, isWorker, isEnvFile } from './lib.mjs';

const { input, r, cfg } = start();
const ti = input.tool_input || {};
const p = rel(r, ti.file_path || ti.path || '');
const no = (rule, msg) => { logHit(r, rule, p); deny(`[harness ${rule}] ${msg}`); };
if (p && isEnvFile(p)) no('R-env', 'reading .env values is blocked. Names only: cut -d= -f1 .env');
if (p.startsWith('.harness/')) {
  const state = loadState(r);
  if (p.startsWith('.harness/sessions') && state.active_run?.role !== 'retro') no('R-read', 'session logs are read only during a retro.');
  if (isWorker(input) && p.startsWith('.harness/out')) {
    const pk = activePacket(r, state);
    const ok = pk && (p.startsWith(pk.out_dir.replace(/\/$/, '')) || (pk.role === 'reader' && p.startsWith('.harness/out/')));
    if (!ok) no('R-read', 'workers read only their own out_dir.');
  }
}
if (!isWorker(input) && input.tool_name === 'Read' && !ti.limit && !/\.(png|jpe?g|gif|webp|pdf|ipynb)$/i.test(p)) {
  const max = cfg.read_max_bytes || 65536;
  let size = 0; try { size = fs.statSync(path.resolve(r, ti.file_path)).size; } catch {}
  if (size > max) no('R-big-read', `${p} is ${size} bytes. Read part of it (offset + limit), or run: brief PROJECT reader "<question about ${p}>"`);
}
allow();
