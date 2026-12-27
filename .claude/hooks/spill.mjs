// PostToolUse, main session: keep bulk out of the chat.
// Large Bash or MCP output is saved to disk and replaced by a preview. A bad or oversized worker return is replaced too.
import fs from 'node:fs';
import { start, H, out, allow, logHit, isWorker, readJSON, safeState } from './lib.mjs';

const { input, r, cfg } = start();
if (isWorker(input)) allow();
const tool = input.tool_name || '';
const resp = input.tool_response;
const max = cfg.spill_max_bytes || 4096;
const replace = v => out({ hookSpecificOutput: { hookEventName: 'PostToolUse', updatedToolOutput: v } });

function spill(text) {
  const id = String(input.tool_use_id || Date.now()).replace(/[^\w-]/g, '');
  fs.mkdirSync(H(r, 'out', 'spill'), { recursive: true });
  fs.writeFileSync(H(r, 'out', 'spill', `${id}.txt`), text);
  const lines = text.split('\n');
  const preview = lines.length > 20 ? [...lines.slice(0, 10), '…', ...lines.slice(-10)] : lines;
  logHit(r, 'R-spill', `${tool} ${text.length}B`);
  return `[harness spill] ${Buffer.byteLength(text)} bytes saved to .harness/out/spill/${id}.txt (${lines.length} lines). To dig into it: brief PROJECT reader "<question about that file>". Preview, first and last 10 lines:\n${preview.map(l => l.slice(0, 200)).join('\n').slice(0, 2500)}`;
}

if (tool === 'Bash' && resp && typeof resp === 'object' && !resp.isImage) {
  const text = `${resp.stdout || ''}${resp.stderr ? '\n[stderr]\n' + resp.stderr : ''}`;
  if (Buffer.byteLength(text) > max) replace({ ...resp, stdout: spill(text), stderr: '', interrupted: Boolean(resp.interrupted), isImage: false });
}
if (tool.startsWith('mcp__') && resp !== undefined) {
  const text = typeof resp === 'string' ? resp : JSON.stringify(resp);
  if (Buffer.byteLength(text) > max) { const s = spill(text); replace(Array.isArray(resp) ? [{ type: 'text', text: s }] : s); }
}
if (/^(Agent|Task)$/.test(tool) && Array.isArray(resp?.content)) {
  const run = safeState(r).active_run;
  const ret = run && readJSON(H(r, 'out', run.run_id, 'return.json'), null);
  const size = Buffer.byteLength(resp.content.map(c => c.text || '').join(''));
  if (run && ((ret && !ret.valid) || size > (cfg.return_max_bytes || 2048) + 1024)) {
    logHit(r, 'R-return-replaced', run.run_id);
    replace({ ...resp, content: [{ type: 'text', text: `[harness R-return] ${run.run_id} did not give a valid return (${ret?.problems?.join('; ') || `${size} bytes`}). Its text is saved in .harness/out/${run.run_id}/raw-return.txt. Brief the job again, smaller.` }] });
  }
}
allow();
