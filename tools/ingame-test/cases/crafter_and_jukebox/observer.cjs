// 仅使用运行器已安装的协议依赖，监听当前隔离服的唱片事件与同连接屏障。
const { createRequire } = require('node:module');
const load = createRequire(process.cwd() + '/package.json');
const mc = load('minecraft-protocol');
const mcData = load('minecraft-data');
const [port, version, username] = process.argv.slice(2);
const emit = value => process.stdout.write(JSON.stringify(value) + '\n');
// 旧版协议库解码诊断信息转到 stderr，避免污染 stdout JSON 行流。
console.log = console.error;
const data = mcData(version);
const protoVersion = mc.supportedVersions.includes(version) ? version : (data?.version?.minecraftVersion || version);
const customPackets = protoVersion === '1.21.1' && data ? {
    [data.version.majorVersion]: {
        play: { toClient: { types: { packet_declare_recipes: 'restBuffer' } } }
    }
} : undefined;
const client = mc.createClient({ host: '127.0.0.1', port: Number(port), version: protoVersion, username, auth: 'offline', customPackets });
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
    const marker = JSON.stringify(p.content).match(/RECORD_OBSERVER_(inside|end)/);
    if (marker) emit(marker[1]);
});
client.on('error', err => emit(String(err)));
client.on('end', reason => { emit(String(reason)); process.exit(0); });
