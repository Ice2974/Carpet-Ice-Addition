## 通用机制说明

### 配方冲突锁定

配方类规则通过对应的内置数据包提供本模组自带配方。规则启用时选中该数据包，规则关闭时取消选中并触发 vanilla 资源 reload。若其他数据包或模组提供了与这些自带配方同产物的配方，对应规则会在运行时自动锁定为 `false`。

已完成加载后，后续资源重载若改变了内置数据包的选中状态，仍会按规则当前的有效状态重新协调；连续重载却无法应用目标状态时会停止自动重试。

锁定后：

- 本模组内置数据包被取消选中；
- 外部数据包 / 模组配方继续生效；
- `/carpet <规则名>` 查看时显示为 `false`；
- `/carpet <规则名> true` 会被拒绝；
- 所有在线玩家会收到提示；
- `carpet.conf` 不会被修改，只是被锁定的规则失效；
- 移除冲突数据包后执行 `/reload` 可解除锁定，并按原配置恢复。

### 分类定义

- `ICE`：Carpet Ice Addition 专属分类标签。
- `FEATURE`：明显改变或扩展游戏机制、特性或行为的规则；仅提供提醒、信息展示等辅助功能的规则不属于此类。
- `SURVIVAL`：面向生存模式玩法，在创造模式下通常没有实际用途的规则。
- `CREATIVE`：面向创造模式玩法，在生存模式下通常没有实际用途的规则。
- `CLIENT`：规则涉及客户端行为，需要客户端也完整安装 Carpet 和本模组才会完全生效；仅在服务端安装时，这些规则只能部分生效。
- `BOT`：与 Carpet 假人相关的规则，包括假人的显示、交互及行为调整。

## 规则

### 背压合成器 (backpressureCrafter)

合成器面朝容器无法完整接收主产物时阻止本次合成；合成余物保持原版处理。

- 类型: `boolean`
- 默认值: `false`
- 可选值: `false`, `true`
- 分类: `ICE`, `FEATURE`

### 信标忽略遮挡 (beaconIgnoresObstruction)

使信标无视上方方块的遮挡并正常工作。

- 类型: `boolean`
- 默认值: `false`
- 可选值: `false`, `true`
- 分类: `ICE`, `FEATURE`, `CLIENT`

### 信标合适工具补齐 (beaconProperToolFix)

使镐成为挖掘信标的合适工具。

- 类型: `boolean`
- 默认值: `false`
- 可选值: `false`, `true`
- 分类: `ICE`, `BUGFIX`, `SURVIVAL`, `CLIENT`

### 基岩版穿刺移植 (bedrockImpalingPort)

使穿刺附魔像基岩版一样，对处于水中或雨中的任意目标造成额外伤害。

- 类型: `boolean`
- 默认值: `false`
- 可选值: `false`, `true`
- 分类: `ICE`, `FEATURE`

### 更好的三叉戟消失条件 (betterTridentDespawnCondition)

三叉戟插入方块且保持静止 1200 游戏刻后才会消失。

- 类型: `boolean`
- 默认值: `false`
- 可选值: `false`, `true`
- 分类: `ICE`, `FEATURE`

### 假人Tab栏名称前缀 (botTabListNamePrefix)

为Tab栏中的假人添加前缀，可使用 `&` 代替分节符。

- 类型: `String`
- 默认值: `#none`
- 参考值: `#none`, `[Bot]`
- 分类: `ICE`, `BOT`

### 假人Tab栏名称后缀 (botTabListNameSuffix)

为Tab栏中的假人添加后缀，可使用 `&` 代替分节符。

- 类型: `String`
- 默认值: `#none`
- 参考值: `#none`, `[Fake]`
- 分类: `ICE`, `BOT`

### 方解石切石配方 (calciteStonecuttingRecipe)

允许使用切石机将滴水石块加工为方解石。

- 类型: `boolean`
- 默认值: `false`
- 可选值: `false`, `true`
- 分类: `ICE`, `FEATURE`, `SURVIVAL`

### Carpet单人退出崩溃修复 (carpetSingleplayerExitCrashFix) `MC<=1.21.1`

修复客户端进入过 Carpet 服务器后，再退出单人世界可能触发的 Carpet 崩溃。

- 类型: `boolean`
- 默认值: `true`
- 可选值: `false`, `true`
- 分类: `ICE`, `BUGFIX`, `CLIENT`

### 间歇泉生成朱砂 (cinnabarFromGeysers) `MC>=26.2`

活跃的间歇泉每秒将其水柱侧面的一块普通硫磺转化为朱砂。

- 类型: `boolean`
- 默认值: `false`
- 可选值: `false`, `true`
- 分类: `ICE`, `FEATURE`

### 掉落物清理指令 (commandKillItem)

控制 /killitem 命令权限。

- 类型: `String`
- 默认值: `ops`
- 可选值: `false`, `true`, `ops`, `0`, `1`, `2`, `3`, `4`
- 分类: `ICE`, `COMMAND`

### 机器状态检查命令 (commandMachineStatus)

控制 /machineStatus 命令权限。

- 类型: `String`
- 默认值: `ops`
- 可选值: `false`, `true`, `ops`, `0`, `1`, `2`, `3`, `4`
- 分类: `ICE`, `COMMAND`

### 下界门创建控制命令 (commandNetherPortalCreationController)

控制 /netherPortalCreationController 命令权限。

- 类型: `String`
- 默认值: `ops`
- 可选值: `false`, `true`, `ops`, `0`, `1`, `2`, `3`, `4`
- 分类: `ICE`, `COMMAND`

### 弱加载命令 (commandWeakload)

控制 /weakload 命令权限。

- 类型: `String`
- 默认值: `ops`
- 可选值: `false`, `true`, `ops`, `0`, `1`, `2`, `3`, `4`
- 分类: `ICE`, `COMMAND`

### 可合成珊瑚块 (craftableCoralBlocks)

允许使用 9 个同种类珊瑚扇合成对应的珊瑚块，死珊瑚扇同样生效。

- 类型: `boolean`
- 默认值: `false`
- 可选值: `false`, `true`
- 分类: `ICE`, `FEATURE`, `SURVIVAL`

### 可合成冰块 (craftableIce) `MC>=26.4`

允许使用 4 个冰锥合成 1 个冰块。

- 类型: `boolean`
- 默认值: `false`
- 可选值: `false`, `true`
- 分类: `ICE`, `FEATURE`, `SURVIVAL`

### 切石机 Ctrl+Q 修复 (ctrlQStonecuttingFix) `MC<=1.21.1`

允许在切石机输出槽使用 Ctrl+Q 一次丢出整组产物。

- 类型: `boolean`
- 默认值: `false`
- 可选值: `false`, `true`
- 分类: `ICE`, `BUGFIX`

### 自定义末地平台位置 (customEndPlatformPosition)

允许自定义实体通过末地传送门进入末地时生成的末地黑曜石平台中心位置，并同步调整进入末地后及匹配末地返回折跃门的落点。

- 类型: `String`
- 默认值: `vanilla`
- 参考值: `vanilla`, `-100,49,0`
- 实际可接受格式: `vanilla` 或 `x,y,z`
- 分类: `ICE`, `FEATURE`

### 禁用空中挖掘惩罚 (disableAirborneMiningPenalty)

使玩家未站在地面上时不再受到挖掘速度惩罚。

- 类型: `boolean`
- 默认值: `false`
- 可选值: `false`, `true`
- 分类: `ICE`, `FEATURE`, `SURVIVAL`, `CLIENT`

### 禁用紫水晶生长 (disableAmethystGrowth)

紫水晶母岩不会再通过随机刻生成紫水晶芽，或推进紫水晶芽生长。

- 类型: `boolean`
- 默认值: `false`
- 可选值: `false`, `true`
- 分类: `ICE`, `FEATURE`

### 禁用重力方块复制维度检查 (disableFallingBlockDuplicationDimensionCheck)

允许重力方块在跨越任意维度传送时触发原版复制行为，不再要求传送涉及末地。

- 类型: `boolean`
- 默认值: `false`
- 可选值: `false`, `true`
- 分类: `ICE`, `FEATURE`

### 禁用非法字符检查 (disableIllegalTextCharacterCheck)

跳过原版的文本字符合法性检查，允许使用原版通常会拦截的字符，例如分节符。

- 类型: `boolean`
- 默认值: `false`
- 可选值: `true`, `false`
- 分类: `ICE`, `FEATURE`, `CLIENT`

### 禁用海带自然生长 (disableKelpNaturalGrowth)

禁用海带由随机刻触发的自然生长。

- 类型: `boolean`
- 默认值: `false`
- 可选值: `false`, `true`
- 分类: `ICE`, `FEATURE`

### 禁用下界门激活维度检查 (disableNetherPortalDimensionCheck)

禁用下界门激活时的维度检查，使其可以在任意维度激活。

- 类型: `boolean`
- 默认值: `false`
- 可选值: `false`, `true`
- 分类: `ICE`, `FEATURE`

### 禁用菌岩退化 (disableNyliumDecay)

绯红菌岩和诡异菌岩在上方被方块遮挡时不会退化为下界岩。

- 类型: `boolean`
- 默认值: `false`
- 可选值: `false`, `true`
- 分类: `ICE`, `FEATURE`

### 禁止伤害已驯服生物 (disablePlayerAttackingTamedMobs)

若 PVP 开启则玩家不能伤害自己驯服的生物；若 PVP 关闭，则玩家不能伤害任何玩家拥有的已驯服生物。

> 影响范围包括猫、狼、鹦鹉、鹦鹉螺、僵尸鹦鹉螺、马、驴、骡、僵尸马、骷髅马、驼羊、行商驼羊。

- 类型: `boolean`
- 默认值: `false`
- 可选值: `false`, `true`
- 分类: `ICE`, `FEATURE`

### 海底废墟溺尸重生 (drownedSpawningInOceanRuins)

允许溺尸在海底废墟中持续生成。

- 类型: `boolean`
- 默认值: `false`
- 可选值: `false`, `true`
- 分类: `ICE`, `FEATURE`

### 轻松铜类氧化 (easyCopperOxidation)

发射器向未涂蜡且可继续氧化的铜类方块发射水瓶时，方块的氧化阶段推进一级，水瓶变为空玻璃瓶。

- 类型: `boolean`
- 默认值: `false`
- 可选值: `false`, `true`
- 分类: `ICE`, `FEATURE`, `DISPENSER`

### 轻松含水放置 (easyWaterloggedBlockPlacement)

允许玩家在副手持有水桶时，将支持含水状态的方块直接放置为含水状态（水会蒸发的维度除外）。

- 类型: `boolean`
- 默认值: `false`
- 可选值: `false`, `true`
- 分类: `ICE`, `FEATURE`

### 附魔金苹果效果回调 (enchantedGoldenAppleEffectRollback)

使附魔金苹果的食用效果恢复至 Java 版 1.8：获得 30 秒生命恢复 V、2 分钟伤害吸收 I、5 分钟抗性提升 I和5分钟抗火 I。

- 类型: `boolean`
- 默认值: `false`
- 可选值: `false`, `true`
- 分类: `ICE`, `FEATURE`, `SURVIVAL`

### 强化三叉戟 (enhancedTrident)

使三叉戟能够在一次移动中命中多个实体，并在静止后再次被移动时重新获得伤害能力。

- 类型: `boolean`
- 默认值: `false`
- 可选值: `false`, `true`
- 分类: `ICE`, `FEATURE`

### 假人免疫荆棘反伤 (fakePlayerIgnoreThornsDamage)

假人在攻击带有荆棘附魔的生物或玩家时，不会受到荆棘造成的反伤。

- 类型: `boolean`
- 默认值: `false`
- 可选值: `false`, `true`
- 分类: `ICE`, `FEATURE`, `SURVIVAL`, `BOT`

### 霜冰合适工具补齐 (frostedIceProperToolFix)

将镐定为破坏霜冰的合适工具。

- 类型: `boolean`
- 默认值: `false`
- 可选值: `false`, `true`
- 分类: `ICE`, `BUGFIX`, `SURVIVAL`, `CLIENT`

### 类冰岩浆块 (iceLikeMagmaBlocks)

玩家使用不带精准采集的工具破坏岩浆块时不掉落岩浆块，并根据类似冰块的判定逻辑，在下方为有效固体支撑或液体支撑时生成岩浆源。

- 类型: `boolean`
- 默认值: `false`
- 可选值: `false`, `true`
- 分类: `ICE`, `FEATURE`, `SURVIVAL`

### 铁傀儡生成优化 (ironGolemSpawningOptimization)

将村民命名为 iron_golem 时，将其 AI 精简为面向恐吓式刷铁机的最小行为集。

> IDLE / MEET / PLAY / WORK 活动任务被整表跳过（含 gossip 交流、跟随 / 张望交易玩家等），不再发起找工作点 / 找聚会点的 48 格 POI 扫描与寻路；认床（HOME）能力保持原版。命名村民白天保持静止，仅保留优先级 99 的日程切换，夜间按日程进入 REST 睡眠、或经 CORE 的恐慌（PANIC）触发铁傀儡生成。响钟时，在没有附近活跃袭击阻止的情况下，村民会按原版进入 HIDE 活动并随之起床；若存在有效躲藏点/可用床，则按原版条件退出躲藏并回床再睡。

- 类型: `boolean`
- 默认值: `false`
- 可选值: `false`, `true`
- 分类: `ICE`, `FEATURE`, `OPTIMIZATION`

### 可固定展示框 (itemFrameFixed)

允许玩家用玻璃板右键已放入物品的物品展示框或荧光物品展示框，使其固定；固定后的展示框可用斧头右键解除固定。

> 规则关闭后，固定的展示框会继续保持固定状态

- 类型: `boolean`
- 默认值: `false`
- 可选值: `false`, `true`
- 分类: `ICE`, `FEATURE`

### 可隐形展示框 (itemFrameInvisible)

允许玩家用幻翼膜右键已放入物品的物品展示框或荧光物品展示框，使其隐形。

> 规则关闭后，隐形的展示框会继续保持隐形状态

- 类型: `boolean`
- 默认值: `false`
- 可选值: `false`, `true`
- 分类: `ICE`, `FEATURE`

### 岩浆流体刻延迟 (lavaFluidTickDelay)

自定义岩浆的流动延迟，单位为游戏刻。

> `vanilla`: 不接管，交由原版及其它模组计算\
> `freeze`: 冻结流体，使其停止流动

- 类型: `String`
- 默认值: `vanilla`
- 建议值: `freeze`, `vanilla`
- 实际可接受值: `vanilla`、`freeze` 或 `1` 至 `72000` 的整数
- 分类: `ICE`, `FEATURE`

### 回档前机器状态警告 (machineStatusRollbackWarning)

玩家输入已适配的回档命令时，检查已保存的机器状态；如果存在未处于保存关机状态的机器，则向该玩家发送警告提示。

> 默认适配的备份 Mod：Quick Backup Multi（`/qb`, `/quickbackupmulti`）。\
> 默认适配的 MCDR 插件：Quick Backup Multi（`!!qb`）、Prime Backup（`!!pb`）、Chunk Backup（`!!cb`）。\
> 可在全局 `config/carpet-ice-addition/machine_status_rollback_warning.json` 中配置需要检测的回档命令。\
> `rollbackCommandPatterns` 缺省或为 `null` 时使用默认匹配规则；显式设为 `[]` 时不匹配任何命令。

- 类型: `boolean`
- 默认值: `false`
- 可选值: `false`, `true`
- 分类: `ICE`

### 温顺的监守者 (meekWarden)

阻止监守者对玩家产生敌意并将玩家设为攻击目标，但不会阻止其感知玩家产生的振动。

- 类型: `boolean`
- 默认值: `false`
- 可选值: `false`, `true`
- 分类: `ICE`, `FEATURE`, `SURVIVAL`

### 禁止自然生成持矛生物 (mobsSpawnWithoutSpears) `MC>=1.21.11`

僵尸、僵尸村民、尸壳、僵尸猪灵和猪灵在自然生成时不会手持长矛。

- 类型: `boolean`
- 默认值: `false`
- 可选值: `false`, `true`
- 分类: `ICE`, `FEATURE`

### 命名游商不消失 (namedWanderingTraderPersistence)

被命名的流浪商人不会自然消失。

- 类型: `boolean`
- 默认值: `false`
- 可选值: `false`, `true`
- 分类: `ICE`, `FEATURE`

### 命名牌重复命名修复 (nameTagDuplicateNamingFix)

当命名牌上的名称与实体当前自定义名称相同时，阻止重复命名，避免浪费命名牌。

- 类型: `boolean`
- 默认值: `false`
- 可选值: `false`, `true`
- 分类: `ICE`, `BUGFIX`

### 幻翼生成预警 (phantomSpawnWarning)

玩家达到原版幻翼生成的失眠时间阈值时，会在夜晚开始时提醒玩家及时睡觉。

- 类型: `boolean`
- 默认值: `false`
- 可选值: `false`, `true`
- 分类: `ICE`, `SURVIVAL`

### 便携无限水 (portableInfiniteWater)

当玩家主手和副手均持有原版水桶时，使用水桶不会消耗其中的水。

- 类型: `boolean`
- 默认值: `false`
- 可选值: `false`, `true`
- 分类: `ICE`, `FEATURE`, `SURVIVAL`

### 唱片世界事件时序修复 (recordWorldEventFix)

修复了将唱片快速放入唱片机后又迅速取出时，音乐仍可能继续播放，且多个唱片音频可能重叠的问题，详见 MC-112245。

- 类型: `boolean`
- 默认值: `false`
- 可选值: `false`, `true`
- 分类: `ICE`, `BUGFIX`

### 可再生粗铁 (renewableRawIron)

大师级石匠村民可用 4 至 8 颗绿宝石购买 1 个粗铁块，作为额外交易加入。

> 规则只影响交易列表的**生成**，不修改已经生成的交易列表。

- 类型: `boolean`
- 默认值: `false`
- 可选值: `false`, `true`
- 分类: `ICE`, `FEATURE`

### 可采集霜冰 (silkTouchFrostedIce)

使用任意带有精准采集附魔的工具破坏霜冰时，会掉落 1 个普通冰。

- 类型: `boolean`
- 默认值: `false`
- 可选值: `false`, `true`
- 分类: `ICE`, `FEATURE`, `SURVIVAL`

### 音波击杀掉落回响碎片 (sonicBoomDropsEchoShards)

被坚守者音波攻击直接杀死且满足原版战利品掉落条件的非玩家生物会额外掉落一个回响碎片。

- 类型: `boolean`
- 默认值: `false`
- 可选值: `false`, `true`
- 分类: `ICE`, `FEATURE`

### 刷怪笼忽略隐身玩家 (spawnersIgnoreInvisiblePlayers)

普通刷怪笼、试炼刷怪笼和不祥试炼刷怪笼在判定附近玩家时会忽略隐身玩家。

- 类型: `boolean`
- 默认值: `false`
- 可选值: `false`, `true`
- 分类: `ICE`, `FEATURE`

### 可切制雪砖 (stonecuttableSnowBricks) `MC>=26.4`

允许使用切石机将雪砖加工为雪砖台阶、雪砖楼梯和雪砖墙。

- 类型: `boolean`
- 默认值: `false`
- 可选值: `false`, `true`
- 分类: `ICE`, `FEATURE`, `SURVIVAL`

### 坚韧的铁砧 (toughAnvil)

防止铁砧因使用或坠落而损坏，可配置仅防止使用或仅防止坠落。

> `true`：同时阻止使用和坠落造成的铁砧自身损坏。\
> `useOnly`：仅阻止使用（铁砧 GUI 内修复、附魔、重命名等取物操作）造成的损坏，坠落损坏保持原版。\
> `fallOnly`：仅阻止坠落（重力方块落地）造成的损坏，使用损坏保持原版。

- 类型: `String`
- 默认值: `false`
- 可选值: `false`, `true`, `useOnly`, `fallOnly`
- 分类: `ICE`, `FEATURE`

### 气泡柱生成凝灰岩 (tuffFromBubbleColumns)

岩浆向下流入下沉气泡柱时生成凝灰岩。

- 类型: `boolean`
- 默认值: `false`
- 可选值: `false`, `true`
- 分类: `ICE`, `FEATURE`

### 村民交易优化 (villagerTradingOptimization)

当村民被命名为 trade 时，将其 AI 精简为面向固定式村民交易所的最小行为集。

> CORE 仅保留防溺水、工作站有效性校验、无寻路的近距离工作站认领（工作站需位于补货判定距离约 1.73 格内才会被认领，认领后仍可正常绑定工作站、赋职业与失业重置）\
> WORK 仅保留补货行为，每日补货次数、间隔、跨日重置等补货硬语义与原版一致。村民不会为工作站寻路或移动，其余活动（见面、休息、空闲、恐慌、袭击、玩耍等）的任务列表被清空。\
> 工作站绑定会定期校验，不受原版近距离校验范围限制；失效或跨维度的绑定会释放后重新尝试认领附近工作站，仍有效的远处绑定保留。

- 类型: `boolean`
- 默认值: `false`
- 可选值: `false`, `true`
- 分类: `ICE`, `FEATURE`, `OPTIMIZATION`

### 虚空伤害触发图腾 (voidDamageTriggersTotem)

允许虚空伤害触发不死图腾。

- 类型: `boolean`
- 默认值: `false`
- 可选值: `false`, `true`
- 分类: `ICE`, `FEATURE`, `SURVIVAL`

### 水流体刻延迟 (waterFluidTickDelay)

自定义水的流动延迟，单位为游戏刻。

> `vanilla`: 不接管，交由原版及其它模组计算\
> `freeze`: 冻结流体，使其停止流动

- 类型: `String`
- 默认值: `vanilla`
- 建议值: `freeze`, `vanilla`
- 实际可接受值: `vanilla`、`freeze` 或 `1` 至 `72000` 的整数
- 分类: `ICE`, `FEATURE`

### 羊毛抑制幽匿蔓延 (woolSuppressesSculkSpread)

当幽匿催发体上方放置羊毛时，阻止其产生幽匿系列方块并取消已在进行中的蔓延，同时保留附近生物死亡时阻止经验球生成的特性。

- 类型: `boolean`
- 默认值: `false`
- 可选值: `false`, `true`
- 分类: `ICE`, `FEATURE`
