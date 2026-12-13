/**
 * Persistent AGY Orchestrator & VM Orientation Tools for VM MCP servers.
 *
 * Gives GrokBot:
 *  - agy_ask:          Send a prompt to a persistent named AGY channel (default: "orchestrator").
 *                      Reuses the channel's conversation_id instead of spawning a new session each time.
 *                      Enforces single-writer safety (refuses concurrent turns on the same channel).
 *  - agy_channels:     List all persistent AGY channels, resume commands, and busy state.
 *  - agy_channel_bind: Bind an existing agy conversation_id to a named channel.
 *  - vm_brief:         One-call orientation: persistent AGY channels + vm-index/INDEX.md + session-map.md.
 *  - vm_search:        Fast local FTS5/hybrid search via /usr/local/bin/vm-search.
 *
 * Sanitized production source: agy-orchestrator.mjs
 */

import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { execFile } from 'node:child_process';
import { promisify } from 'node:util';

const execFileAsync = promisify(execFile);

let ctx = {
  stateDir: process.env.MCP_STATE_DIR || '/var/lib/mcp-server',
  agyJobs: new Map(),
  spawnAgyJob: null,
  hostname: os.hostname(),
};

let channelsFile = process.env.AGY_CHANNELS_FILE || '/var/lib/mcp-server/agy-channels.json';
let channels = {}; // channelSlug -> { channel, conversation_id, cwd, created_at, last_used, turns, last_job_id, last_prompt_preview, history: [] }

function loadChannels() {
  try {
    if (fs.existsSync(channelsFile)) {
      const raw = JSON.parse(fs.readFileSync(channelsFile, 'utf8'));
      if (raw && typeof raw === 'object' && raw.channels && typeof raw.channels === 'object') {
        channels = raw.channels;
      }
    }
  } catch (e) {
    console.error('agy-orchestrator: could not load channels:', e.message);
  }
}

function saveChannels() {
  try {
    const tmp = `${channelsFile}.tmp`;
    fs.writeFileSync(tmp, JSON.stringify({ updated_at: new Date().toISOString(), channels }, null, 2) + '\n', { mode: 0o600 });
    fs.renameSync(tmp, channelsFile);
  } catch (e) {
    console.error('agy-orchestrator: could not save channels:', e.message);
  }
}

function normalizeChannel(raw) {
  const s = String(raw || 'orchestrator').trim().toLowerCase().replace(/[^a-z0-9_-]+/g, '-').replace(/^-+|-+$/g, '');
  if (!s) return 'orchestrator';
  return s.slice(0, 48);
}

/**
 * Sync any completed job's conversation_id back into channels.
 * Called on read and before spawning so even if a job finished asynchronously,
 * its newly created conversation_id is immediately persisted on the channel.
 */
function reconcileChannelsFromJobs() {
  let dirty = false;
  for (const ch of Object.values(channels)) {
    if (!ch.last_job_id) continue;
    const job = ctx.agyJobs.get(ch.last_job_id);
    if (!job) continue;
    if (job.conversation_id && ch.conversation_id !== job.conversation_id) {
      ch.conversation_id = job.conversation_id;
      dirty = true;
    }
  }
  if (dirty) saveChannels();
}

function findRunningJobForChannel(slug, convId) {
  for (const job of ctx.agyJobs.values()) {
    if (job.status !== 'running') continue;
    if (job.channel === slug) return job;
    if (convId && job.conversation_id === convId) return job;
  }
  return null;
}

export function initAgyOrchestrator({ stateDir, agyJobs, spawnAgyJob, hostname }) {
  if (stateDir) ctx.stateDir = stateDir;
  if (agyJobs) ctx.agyJobs = agyJobs;
  if (spawnAgyJob) ctx.spawnAgyJob = spawnAgyJob;
  if (hostname) ctx.hostname = hostname;
  channelsFile = path.join(ctx.stateDir, 'agy-channels.json');
  fs.mkdirSync(ctx.stateDir, { recursive: true, mode: 0o700 });
  loadChannels();
}

export function notifyAgyJobFinished(job) {
  if (!job || !job.channel) return;
  const ch = channels[job.channel];
  if (!ch) return;
  if (job.conversation_id && ch.conversation_id !== job.conversation_id) {
    ch.conversation_id = job.conversation_id;
    saveChannels();
  }
}

export const AGY_ORCH_TOOLS = [
  {
    name: 'agy_ask',
    description:
      'PREFERRED way to think or run multi-step work with Antigravity (agy) on this VM. ' +
      'Reuses a persistent named agy conversation (default channel: "orchestrator") instead of spawning a new session every time. ' +
      'Pass a topic/initiative slug in `channel` (e.g. "infra", "web-app") to keep a separate persistent agy session for that stream. ' +
      'Returns immediately with job_id; poll agy_status for output.',
    inputSchema: {
      type: 'object',
      properties: {
        prompt: { type: 'string', description: 'Prompt or task for the persistent agy session' },
        channel: {
          type: 'string',
          description: 'Persistent channel name (default "orchestrator"). Use an initiative slug for dedicated long-running streams.',
        },
        cwd: { type: 'string', description: 'Workspace directory (defaults to channel cwd or /root)' },
        mode: { type: 'string', enum: ['auto', 'accept-edits', 'plan'], description: 'Execution mode (default auto)' },
        model: { type: 'string', description: 'Optional model override' },
        effort: { type: 'string', enum: ['low', 'medium', 'high', 'xhigh', 'max'], description: 'Optional reasoning effort' },
        reset: {
          type: 'boolean',
          description: 'If true, archives the current conversation_id for this channel and starts a fresh one (default false)',
        },
        notify_telegram: { type: 'boolean', description: 'Send a Telegram completion ping when done (default false)' },
      },
      required: ['prompt'],
    },
    annotations: { readOnlyHint: false, destructiveHint: true, idempotentHint: false },
  },
  {
    name: 'agy_channels',
    description:
      'List all persistent named agy channels on this VM (including the default "orchestrator" session), their conversation IDs, resume commands (`agy -r <id>`), turn counts, and busy state.',
    inputSchema: {
      type: 'object',
      properties: {
        include_history: { type: 'boolean', description: 'Include previously reset conversation IDs (default false)' },
      },
    },
    annotations: { readOnlyHint: true, destructiveHint: false, idempotentHint: true },
  },
  {
    name: 'agy_channel_bind',
    description:
      'Bind an existing agy conversation_id (e.g. one the operator started in SSH) to a named channel so future agy_ask calls continue that exact conversation.',
    inputSchema: {
      type: 'object',
      properties: {
        channel: { type: 'string', description: 'Channel name (e.g. "orchestrator" or initiative slug)' },
        conversation_id: { type: 'string', description: 'Existing agy conversation ID to bind' },
        cwd: { type: 'string', description: 'Optional default working directory for this channel' },
      },
      required: ['channel', 'conversation_id'],
    },
    annotations: { readOnlyHint: false, destructiveHint: false, idempotentHint: true },
  },
  {
    name: 'vm_brief',
    description:
      'One-call orientation for this VM: returns persistent agy channels, active agy jobs, vm-index/INDEX.md (projects, services, ports, routes), session-map.md (initiatives & sessions), and agy-sessions.md.',
    inputSchema: {
      type: 'object',
      properties: {
        include_index: { type: 'boolean', description: 'Include vm-index/INDEX.md (default true)' },
        include_session_map: { type: 'boolean', description: 'Include workspace session-map.md (default true)' },
        include_agy_sessions: { type: 'boolean', description: 'Include vm-index/agy-sessions.md (default true)' },
        max_chars_per_doc: { type: 'integer', description: 'Max characters per embedded doc (default 14000, max 40000)' },
      },
    },
    annotations: { readOnlyHint: true, destructiveHint: false, idempotentHint: true },
  },
  {
    name: 'vm_search',
    description:
      'Search this VM\'s local vm-index FTS5/RAG database (/usr/local/bin/vm-search) across all indexed repos, services, configs, docs, and sessions.',
    inputSchema: {
      type: 'object',
      properties: {
        query: { type: 'string', description: 'Search query' },
        k: { type: 'integer', description: 'Max results (1-30, default 10)' },
      },
      required: ['query'],
    },
    annotations: { readOnlyHint: true, destructiveHint: false, idempotentHint: true },
  },
];

const ORCH_TOOL_NAMES = new Set(AGY_ORCH_TOOLS.map(t => t.name));

export function isAgyOrchTool(name) {
  return ORCH_TOOL_NAMES.has(name);
}

function readClipped(filePath, maxChars) {
  try {
    if (!fs.existsSync(filePath)) return null;
    const text = fs.readFileSync(filePath, 'utf8');
    if (text.length <= maxChars) return text;
    return text.slice(0, maxChars) + `\n\n...[truncated at ${maxChars} chars of ${text.length}; use read_file on ${filePath} for more]`;
  } catch (e) {
    return `[error reading ${filePath}: ${e.message}]`;
  }
}

function formatChannelList(includeHistory = false) {
  reconcileChannelsFromJobs();
  return Object.values(channels)
    .sort((a, b) => (b.last_used || '').localeCompare(a.last_used || ''))
    .map(ch => {
      const active = findRunningJobForChannel(ch.channel, ch.conversation_id);
      const out = {
        channel: ch.channel,
        conversation_id: ch.conversation_id || null,
        resume_command: ch.conversation_id ? `agy -r ${ch.conversation_id}` : null,
        cwd: ch.cwd || '/root',
        turns: ch.turns || 0,
        last_used: ch.last_used || null,
        last_job_id: ch.last_job_id || null,
        last_prompt_preview: ch.last_prompt_preview || null,
        busy: Boolean(active),
        active_job_id: active ? active.job_id : null,
      };
      if (includeHistory) out.history = ch.history || [];
      return out;
    });
}

export async function executeAgyOrchTool(name, args = {}) {
  if (name === 'agy_channels') {
    const list = formatChannelList(Boolean(args.include_history));
    return {
      hostname: ctx.hostname,
      total: list.length,
      channels: list,
      tip: 'Call agy_ask(prompt, channel="orchestrator") to reuse the default persistent AGY session, or pass an initiative slug as channel.',
    };
  }

  if (name === 'agy_channel_bind') {
    reconcileChannelsFromJobs();
    const slug = normalizeChannel(args.channel);
    const convId = String(args.conversation_id || '').trim();
    if (!convId) throw new Error('conversation_id is required');
    const prev = channels[slug];
    const history = prev?.history ? [...prev.history] : [];
    if (prev?.conversation_id && prev.conversation_id !== convId) {
      history.push({ conversation_id: prev.conversation_id, replaced_at: new Date().toISOString() });
    }
    channels[slug] = {
      channel: slug,
      conversation_id: convId,
      cwd: args.cwd || prev?.cwd || '/root',
      created_at: prev?.created_at || new Date().toISOString(),
      last_used: new Date().toISOString(),
      turns: prev?.turns || 0,
      last_job_id: prev?.last_job_id || null,
      last_prompt_preview: prev?.last_prompt_preview || null,
      history: history.slice(-20),
    };
    saveChannels();
    return {
      status: 'bound',
      channel: slug,
      conversation_id: convId,
      resume_command: `agy -r ${convId}`,
      cwd: channels[slug].cwd,
    };
  }

  if (name === 'agy_ask') {
    if (!ctx.spawnAgyJob) throw new Error('agy-orchestrator not initialized with spawnAgyJob');
    reconcileChannelsFromJobs();
    const slug = normalizeChannel(args.channel || 'orchestrator');
    const existing = channels[slug];
    const running = findRunningJobForChannel(slug, existing?.conversation_id);
    if (running) {
      return {
        status: 'busy',
        channel: slug,
        active_job_id: running.job_id,
        conversation_id: existing?.conversation_id || running.conversation_id || null,
        started_at: running.started_at,
        note: `Channel "${slug}" already has a running agy job (${running.job_id}). Poll agy_status until it finishes before sending the next turn.`,
      };
    }

    const reset = Boolean(args.reset);
    let convId = existing?.conversation_id || null;
    const history = existing?.history ? [...existing.history] : [];
    if (reset && convId) {
      history.push({ conversation_id: convId, reset_at: new Date().toISOString() });
      convId = null;
    }

    const cwd = args.cwd || existing?.cwd || '/root';
    const spawned = ctx.spawnAgyJob({
      prompt: args.prompt,
      cwd,
      conversationId: convId,
      mode: args.mode || 'auto',
      model: args.model || '',
      effort: args.effort || '',
      sandbox: false,
      notifyTelegram: Boolean(args.notify_telegram),
    });

    const job = ctx.agyJobs.get(spawned.job_id);
    if (job) job.channel = slug;

    channels[slug] = {
      channel: slug,
      conversation_id: convId,
      cwd,
      created_at: existing?.created_at || new Date().toISOString(),
      last_used: new Date().toISOString(),
      turns: (existing?.turns || 0) + 1,
      last_job_id: spawned.job_id,
      last_prompt_preview: String(args.prompt || '').slice(0, 200),
      history: history.slice(-20),
    };
    saveChannels();

    return {
      ...spawned,
      channel: slug,
      reused_conversation: Boolean(convId),
      conversation_id: convId,
      resume_command: convId ? `agy -r ${convId}` : null,
      note: convId
        ? `Continuing persistent channel "${slug}" (${convId}). Poll agy_status with job_id.`
        : `Initializing persistent channel "${slug}". Poll agy_status with job_id; its conversation_id will be saved automatically for future turns.`,
    };
  }

  if (name === 'vm_brief') {
    const maxChars = Math.min(40000, Math.max(1000, Number(args.max_chars_per_doc) || 14000));
    const idxDir = fs.existsSync('/root/.vm-index') ? '/root/.vm-index' : '/home/ubuntu/.vm-index';
    const smPath = fs.existsSync('/root/session-map.md') ? '/root/session-map.md' : '/home/ubuntu/session-map.md';
    const runningJobs = Array.from(ctx.agyJobs.values())
      .filter(j => j.status === 'running')
      .map(j => ({ job_id: j.job_id, channel: j.channel || null, conversation_id: j.conversation_id || null, cwd: j.cwd, started_at: j.started_at }));

    return {
      hostname: ctx.hostname,
      generated_at: new Date().toISOString(),
      agy_channels: formatChannelList(false),
      running_agy_jobs: runningJobs,
      index_md: args.include_index !== false ? readClipped(path.join(idxDir, 'INDEX.md'), maxChars) : undefined,
      session_map_md: args.include_session_map !== false ? readClipped(smPath, maxChars) : undefined,
      agy_sessions_md: args.include_agy_sessions !== false ? readClipped(path.join(idxDir, 'agy-sessions.md'), Math.min(8000, maxChars)) : undefined,
    };
  }

  if (name === 'vm_search') {
    const q = String(args.query || '').trim();
    if (!q) throw new Error('query is required');
    const k = Math.min(30, Math.max(1, Number(args.k) || 10));
    const bin = '/usr/local/bin/vm-search';
    if (!fs.existsSync(bin)) throw new Error(`vm-search not found at ${bin}`);
    const res = await execFileAsync(bin, [q, '-k', String(k)], {
      timeout: 15000,
      maxBuffer: 2 * 1024 * 1024,
      env: { ...process.env, HOME: '/root' },
    });
    return {
      hostname: ctx.hostname,
      query: q,
      k,
      output: (res.stdout || '').trim(),
    };
  }

  throw new Error(`Unknown agy-orchestrator tool: ${name}`);
}
