// 仅使用运行器已安装的协议依赖，监听当前隔离服的唱片事件与同连接屏障。
const { createRequire } = require('node:module');
const mc = createRequire(process.cwd() + '/package.json')('minecraft-protocol');
const [port, version, username] = process.argv.slice(2);
const client = mc.createClient({ host: '127.0.0.1', port: Number(port), version, username, auth: 'offline' });
const emit = value => console.log(JSON.stringify(value));
client.once('login', () => emit('login'));
client.on('position', p => client.write('teleport_confirm', { teleportId: p.teleportId }));
client.on('ping', p => client.write('pong', { id: p.id }));
client.on('world_event', p => {
    if ([1010, 1011].includes(p.effectId)) {
        const { x, y, z } = p.location;
        emit([p.effectId, x, y, z, p.data]);
    }
});
client.on('system_chat', p => {
    const marker = JSON.stringify(p.content).match(/F14_(inside|end)/);
    if (marker) emit(marker[1]);
});
client.on('error', err => emit(String(err)));
client.on('end', reason => { emit(String(reason)); process.exit(0); });
