// 复用运行器安装的协议依赖，仅读写本次隔离服的容器。
const { createRequire } = require('node:module')
const { once } = require('node:events')
const { createInterface } = require('node:readline')
const load = createRequire(require('node:path').resolve('package.json'))
const [version, port, username] = process.argv.slice(2)
// 旧版协议解码器会向控制台写诊断信息，标准输出仅供套件读取 JSON。
console.log = console.error
const data = load('minecraft-data')(version)
const mc = load('minecraft-protocol')
const protoVersion = mc.supportedVersions.includes(version) ? version : (data?.version?.minecraftVersion || version)
// 1.21.1 的配方列表含协议库无法解析的盔甲纹饰组件。仅将此包保留为原始字节，
// 测试直接操作容器，仍完整解码并核对服务端发回的物品槽。
const customPackets = version === '1.21.1' ? {
  [data.version.majorVersion]: {
    play: { toClient: { types: { packet_declare_recipes: 'restBuffer' } } }
  }
} : undefined
const client = mc.createClient({
  host: '127.0.0.1', port: Number(port), username, version: protoVersion, auth: 'offline', customPackets
})
const reply = value => process.stdout.write(JSON.stringify(value) + '\n')
client.on('ping', ({ id }) => client.write('pong', { id }))
client.on('position', ({ teleportId }) => client.write('teleport_confirm', { teleportId }))
client.once('position', () => {
  if (data.protocol.play.toServer.types.packet_player_loaded) client.write('player_loaded', {})
  reply('ready')
})
client.on('end', () => process.exit())
client.on('kick_disconnect', packet => console.error(packet))

let windowId
let sequence = 0
async function snapshot() {
  for (;;) {
    const [packet] = await once(client, 'window_items')
    if (packet.windowId === windowId) {
      return packet.items.map(s => s.itemCount ? [data.items[s.itemId].name, s.itemCount] : null)
    }
  }
}

function click(slot, mode, mouseButton = 0) {
  // 不做客户端预测，使用不匹配的状态号让服务端回传完整槽位。
  client.write('window_click', {
    windowId, stateId: 32767, slot, mode, mouseButton, changedSlots: [],
    cursorItem: data.protocol.types.HashedSlot ? null : { itemCount: 0 }
  })
  return snapshot()
}

async function run() {
  for await (const line of createInterface({ input: process.stdin })) {
    const { action, location, count, cutting } = JSON.parse(line)
    const result = cutting ? 1 : 0
    if (action === 'open') {
      client.write('block_place', {
        hand: 0, location, direction: 1, cursorX: 0.5, cursorY: 1, cursorZ: 0.5,
        insideBlock: false, worldBorderHit: false, sequence: ++sequence
      })
      client.once('open_window', packet => { windowId = packet.windowId })
      let slots = await snapshot()
      // 数字键交换，将快捷栏中每份原料分别放入输入格。
      for (let i = 0; i < count; i++) slots = await click(cutting ? 0 : i + 1, 2, i)
      reply(cutting ? slots.slice(0, 1) : slots.slice(1, 10))
    } else {
      if (cutting) client.write('enchant_item', { windowId, enchantment: 0 })
      // 点击空的背包格，同步选择配方后的结果，再 Shift 点击取出。
      const before = await click(cutting ? 2 : 10, 0)
      const after = await click(result, 1)
      client.write('close_window', { windowId })
      reply([before[result], cutting ? after.slice(0, 2) : after.slice(0, 10)])
    }
  }
  client.end()
}
run().catch(error => { console.error(error); process.exit(1) })
