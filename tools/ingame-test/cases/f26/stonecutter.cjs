/** 仅用于 1.21.1。依赖由运行器安装，公共桥接不提供容器操作。 */
const { createRequire } = require('node:module')
const load = createRequire(process.cwd() + '/package.json')
const mc = load('minecraft-protocol')
const data = load('minecraft-data')('1.21.1')
const [port, username, x, y, z, button, snapshot] = process.argv.slice(2)
const location = { x: +x, y: +y, z: +z }
const client = mc.createClient({
  host: '127.0.0.1', port: +port, username, version: '1.21.1', auth: 'offline'
})

let stage = '等待传送'
let windowId
let input
const stone = data.itemsByName.smooth_stone.id
const slab = data.itemsByName.smooth_stone_slab.id
client.on('end', reason => {
  if (stage !== '完成') throw Error(stage + ': ' + reason)
})
// Fabric 配置握手需要原版客户端响应 ping。
client.on('ping', ({ id }) => client.write('pong', { id }))
client.on('position', p => {
  client.write('teleport_confirm', { teleportId: p.teleportId })
  if (stage !== '等待传送' || p.x !== location.x + 0.5) return
  stage = '打开切石机'
  client.write('block_place', {
    hand: 0, location, direction: 1, cursorX: 0.5, cursorY: 0.5,
    cursorZ: 0.5, insideBlock: false, sequence: 1
  })
})
client.on('open_window', p => { windowId = p.windowId })

function click(slot, mode, mouseButton) {
  // 以过期序号请求服务端回送完整槽位快照，不依赖客户端预测。
  client.write('window_click', {
    windowId, stateId: 0, slot, mode, mouseButton,
    changedSlots: [], cursorItem: { itemCount: 0 }
  })
}

client.on('window_items', p => {
  if (p.windowId !== windowId) return
  const [material, result] = p.items
  if (stage === '打开切石机') {
    const slot = p.items.findIndex(item => item.itemId === stone)
    if (slot < 2) throw Error('背包缺少平滑石头')
    stage = '投料'
    click(slot, 1, 0)
  } else if (stage === '投料') {
    if (material.itemId !== stone) throw Error('投料失败')
    input = material.itemCount
    stage = '选择平滑石台阶'
    client.write('enchant_item', { windowId, enchantment: 0 })
  } else if (stage === '丢弃') {
    stage = '等待掉落检查'
    const fs = require('node:fs')
    fs.writeFileSync(snapshot + '.tmp', JSON.stringify({
      input, left: material.itemCount, output: result.itemCount,
      material: material.itemId === stone, slab: result.itemId === slab,
      carried: p.carriedItem.itemCount,
      inventory: p.items.slice(2).reduce((n, item) => n + item.itemCount, 0)
    }))
    fs.renameSync(snapshot + '.tmp', snapshot)
    // 确认掉落后才关窗，等服务端返还材料再断开连接。
    process.stdin.once('data', () => {
      stage = '等待关窗'
      client.write('close_window', { windowId })
      process.stdin.once('end', () => {
        stage = '完成'
        client.end()
      })
    })
  }
})
client.on('set_slot', p => {
  if (p.windowId !== windowId || stage !== '选择平滑石台阶' || p.slot !== 1) return
  if (p.item.itemId !== slab || p.item.itemCount !== 2) throw Error('台阶配方不符')
  stage = '丢弃'
  click(1, 4, +button)
})
setTimeout(() => { throw Error(stage + '超时') }, 20000).unref()
