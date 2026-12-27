// 极薄无头客户端 NDJSON 桥接进程（基于 minecraft-protocol）。
// 严格限定 4 项最小职责：
//   1. 离线模式登录与协议保活（不维护区块、实体、物品栏或物理世界状态）；
//   2. 发送玩家命令（chat_command）；
//   3. 捕获并转发 system_chat、playerlist_header（HUD）与 disconnect 数据包；
//   4. 主动断连与重连。

import { createRequire } from 'node:module';
import readline from 'node:readline';

const require = createRequire(import.meta.url);
const mc = require('minecraft-protocol');
const mcData = require('minecraft-data');

// 将同协议号的补丁版本号（如 1.21.10 -> 1.21.9、26.1.2 -> 26.1）映射到 minecraft-protocol 受支持基线版本。
function resolveProtocolVersion(version) {
  if (!version) return false;
  if (mc.supportedVersions.includes(version)) return version;
  const info = mcData(version);
  const mapped = info?.version?.minecraftVersion;
  if (mapped && mc.supportedVersions.includes(mapped)) return mapped;
  return version;
}

const clients = new Map();

function emit(obj) {
  process.stdout.write(JSON.stringify(obj) + '\n');
}

// 将 prismarine-nbt 的 { type, value } 结构递归解包为普通 JS 对象，保留全部文本与颜色字段。
function unwrapNbt(node) {
  if (node === null || node === undefined) {
    return null;
  }
  if (typeof node !== 'object') {
    return node;
  }
  if (Array.isArray(node)) {
    return node.map(unwrapNbt);
  }
  if (Object.prototype.hasOwnProperty.call(node, 'type') && Object.prototype.hasOwnProperty.call(node, 'value')) {
    const t = node.type;
    const v = node.value;
    if (t === 'compound' && v && typeof v === 'object') {
      const out = {};
      for (const [k, child] of Object.entries(v)) {
        out[k] = unwrapNbt(child);
      }
      return out;
    }
    if (t === 'list' && v && typeof v === 'object' && Array.isArray(v.value)) {
      return v.value.map((item) => {
        if (v.type === 'compound' && item && typeof item === 'object' && !Object.prototype.hasOwnProperty.call(item, 'type')) {
          const out = {};
          for (const [k, child] of Object.entries(item)) {
            out[k] = unwrapNbt(child);
          }
          return out;
        }
        return unwrapNbt(item);
      });
    }
    if (typeof v === 'bigint') {
      return v.toString();
    }
    return unwrapNbt(v);
  }
  const out = {};
  for (const [k, child] of Object.entries(node)) {
    out[k] = unwrapNbt(child);
  }
  return out;
}

// 兼容 JSON 字符串或已解包 NBT 组件对象
function normalizeComponent(raw) {
  if (raw === null || raw === undefined) {
    return null;
  }
  if (typeof raw === 'string') {
    const trimmed = raw.trim();
    if ((trimmed.startsWith('{') && trimmed.endsWith('}')) || (trimmed.startsWith('[') && trimmed.endsWith(']'))) {
      try {
        return JSON.parse(trimmed);
      } catch {
        return raw;
      }
    }
    return raw;
  }
  return unwrapNbt(raw);
}

// 扁平化文本组件为顺序分段数组 [{ text, color }]（继承父节点颜色，忠实反映客户端实际收到的分段样式）
function extractSegments(comp, inheritedColor = null, out = []) {
  if (comp === null || comp === undefined) {
    return out;
  }
  if (typeof comp === 'string' || typeof comp === 'number' || typeof comp === 'boolean') {
    const text = String(comp);
    if (text.length > 0) {
      out.push({ text, color: inheritedColor });
    }
    return out;
  }
  if (Array.isArray(comp)) {
    for (const item of comp) {
      extractSegments(item, inheritedColor, out);
    }
    return out;
  }
  if (typeof comp === 'object') {
    const color = typeof comp.color === 'string' ? comp.color : inheritedColor;
    if (typeof comp.text === 'string' && comp.text.length > 0) {
      out.push({ text: comp.text, color });
    } else if (typeof comp[''] === 'string' && comp[''].length > 0) {
      // 某些 1.21+ NBT 组件简写形式
      out.push({ text: comp[''], color });
    } else if (typeof comp.translate === 'string') {
      // 若服务端误发送客户端未定义的 translatable，保留 key 便于测试捕获原始翻译键泄漏
      const fallback = typeof comp.fallback === 'string' ? comp.fallback : comp.translate;
      const args = Array.isArray(comp.with)
        ? comp.with.map((w) => extractSegments(w, color, []).map((s) => s.text).join(''))
        : [];
      const rendered = args.length > 0 ? `${fallback}(${args.join(', ')})` : fallback;
      out.push({ text: rendered, color, translate: comp.translate });
    }
    if (Array.isArray(comp.extra)) {
      for (const child of comp.extra) {
        extractSegments(child, color, out);
      }
    }
  }
  return out;
}

function summarizeComponent(raw) {
  const normalized = normalizeComponent(raw);
  const segments = extractSegments(normalized);
  const plain = segments.map((s) => s.text).join('');
  return { raw: normalized, plain, segments };
}

const LOOPBACK_HOSTS = new Set(['127.0.0.1', 'localhost', '::1']);

function handleConnect(req) {
  const { reqId, id, host, port, username, version, timeoutMs = 20000 } = req;
  if (!LOOPBACK_HOSTS.has(String(host || '').trim().toLowerCase())) {
    emit({ reqId, ok: false, error: `refused non-loopback host: ${host}` });
    return;
  }
  if (clients.has(id)) {
    emit({ reqId, ok: false, error: `client id already exists: ${id}` });
    return;
  }

  let settled = false;
  let timer = null;
  const finish = (payload) => {
    if (settled) return;
    settled = true;
    if (timer) clearTimeout(timer);
    emit({ reqId, ...payload });
  };

  let client;
  try {
    const protoVersion = resolveProtocolVersion(version);
    const data = protoVersion ? mcData(protoVersion) : null;
    // 1.21.1 的配方包内含协议库无法解码的盔甲纹饰组件，仅保留原始字节避免控制台噪声或断流
    const customPackets = protoVersion === '1.21.1' && data ? {
      [data.version.majorVersion]: {
        play: { toClient: { types: { packet_declare_recipes: 'restBuffer' } } }
      }
    } : undefined;
    client = mc.createClient({
      host,
      port,
      username,
      version: protoVersion,
      auth: 'offline',
      hideErrors: false,
      checkTimeoutInterval: 30000,
      customPackets,
    });
  } catch (err) {
    finish({ ok: false, error: String(err && err.stack ? err.stack : err) });
    return;
  }

  clients.set(id, { client, username });

  const trace = [];
  client.on('packet', (_data, meta) => {
    if (!settled && trace.length < 40) {
      trace.push(`${meta.state}:${meta.name}`);
    }
  });
  client.on('state', (newState, oldState) => {
    if (!settled && trace.length < 40) {
      trace.push(`state(${oldState}->${newState})`);
    }
  });

  timer = setTimeout(() => {
    try {
      client.end('connect timeout');
    } catch {}
    clients.delete(id);
    finish({ ok: false, error: `connect timeout after ${timeoutMs}ms (state=${client.state}, trace=${trace.join(',')})` });
  }, timeoutMs);

  client.once('login', () => {
    finish({ ok: true, id, username, protocolVersion: client.protocolVersion, version: client.version });
  });

  // 关键：Fabric Networking API 在 Configuration 阶段会发送 ping 检测原版/Fabric 客户端并等待 pong
  client.on('ping', (packet) => {
    try {
      client.write('pong', { id: packet.id });
    } catch {}
  });

  // Play 阶段确认服务端下发的出生/传送坐标，确保玩家实体完整进入在线态
  client.on('position', (packet) => {
    if (packet && packet.teleportId !== undefined) {
      try {
        client.write('teleport_confirm', { teleportId: packet.teleportId });
      } catch {}
    }
  });

  client.on('system_chat', (packet) => {
    const info = summarizeComponent(packet.content ?? packet.formattedMessage);
    emit({
      event: 'system_chat',
      id,
      username,
      overlay: Boolean(packet.isActionBar ?? packet.overlay ?? false),
      plain: info.plain,
      segments: info.segments,
      raw: info.raw,
    });
  });

  client.on('playerlist_header', (packet) => {
    const header = summarizeComponent(packet.header);
    const footer = summarizeComponent(packet.footer);
    emit({
      event: 'tab_list',
      id,
      username,
      header_plain: header.plain,
      footer_plain: footer.plain,
      header_segments: header.segments,
      footer_segments: footer.segments,
      header_raw: header.raw,
      footer_raw: footer.raw,
    });
  });

  client.on('kick_disconnect', (packet) => {
    const info = summarizeComponent(packet.reason);
    emit({ event: 'disconnect', id, username, reason: info.plain, raw: info.raw });
    if (!settled) {
      clients.delete(id);
      finish({ ok: false, error: `kicked during login: ${info.plain}` });
    }
  });

  client.on('disconnect', (packet) => {
    const info = summarizeComponent(packet.reason);
    emit({ event: 'disconnect', id, username, reason: info.plain, raw: info.raw });
    if (!settled) {
      clients.delete(id);
      finish({ ok: false, error: `disconnected during login: ${info.plain}` });
    }
  });

  client.on('error', (err) => {
    const msg = String(err && err.message ? err.message : err);
    emit({ event: 'error', id, username, error: msg });
    if (!settled) {
      clients.delete(id);
      finish({ ok: false, error: msg });
    }
  });

  client.on('end', (reason) => {
    clients.delete(id);
    emit({ event: 'end', id, username, reason: reason ? String(reason) : '' });
    if (!settled) {
      finish({ ok: false, error: `connection ended before login: ${reason || 'unknown'}` });
    }
  });
}

function handleCommand(req) {
  const { reqId, id, command } = req;
  const entry = clients.get(id);
  if (!entry) {
    emit({ reqId, ok: false, error: `client not connected: ${id}` });
    return;
  }
  const normalized = String(command || '').replace(/^\/+/, '');
  try {
    // 使用无签名命令包（测试服已关闭 enforce-secure-profile）
    entry.client.write('chat_command', { command: normalized });
    emit({ reqId, ok: true });
  } catch (err) {
    emit({ reqId, ok: false, error: String(err && err.message ? err.message : err) });
  }
}

function handleDisconnect(req) {
  const { reqId, id } = req;
  const entry = clients.get(id);
  if (entry) {
    clients.delete(id);
    try {
      entry.client.end('test disconnect');
    } catch {}
  }
  emit({ reqId, ok: true });
}

function handleShutdown(req) {
  for (const [, entry] of clients) {
    try {
      entry.client.end('bridge shutdown');
    } catch {}
  }
  clients.clear();
  emit({ reqId: req.reqId, ok: true });
  process.exit(0);
}

const rl = readline.createInterface({ input: process.stdin, crlfDelay: Infinity });
rl.on('line', (line) => {
  const trimmed = line.trim();
  if (!trimmed) return;
  let req;
  try {
    req = JSON.parse(trimmed);
  } catch (err) {
    emit({ event: 'protocol_error', error: `invalid json: ${err}` });
    return;
  }
  switch (req.op) {
    case 'connect':
      handleConnect(req);
      break;
    case 'command':
      handleCommand(req);
      break;
    case 'disconnect':
      handleDisconnect(req);
      break;
    case 'shutdown':
      handleShutdown(req);
      break;
    default:
      emit({ reqId: req.reqId, ok: false, error: `unknown op: ${req.op}` });
  }
});

rl.on('close', () => {
  for (const [, entry] of clients) {
    try {
      entry.client.end('stdin closed');
    } catch {}
  }
  process.exit(0);
});
