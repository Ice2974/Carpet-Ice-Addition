# 记录器列表

用 `/log <记录器>` 切换订阅，`/log <记录器> clear` 退订指定记录器，`/log clear` 退订全部。权限沿用 Carpet 的 `/log`，可用 `defaultLoggers` 设置默认订阅。

## machineStatus

`/log machineStatus` 监控[已登记的全部机器](commands.md#machinestatus)，不受 `commandMachineStatus` 限制，不接受子选项。

只有世界中的方块变化让机器在「运行中」「关机」「异常」之间切换时，才会发送聊天通知，例如 `[机器状态] 刷铁机：关机 → 运行中`。

服务器启动、首次订阅、管理机器记录、区块加载或卸载，以及机器状态未变时均不通知。

通知不限流，也不合并。高频红石可能刷屏，活塞移动方块时的 `moving_piston` 可能短暂触发「异常」。建议监测红石灯或拉杆等状态稳定的方块。

## villagerEvents

`/log villagerEvents [选项]` 记录村民事件，默认选项为 `all`。

| 选项 | 事件 |
| --- | --- |
| `all` | 以下全部事件 |
| `death` | 村民死亡，不含转化 |
| `zombified` | 成功转化为僵尸村民 |
| `witch` | 遭雷击后成功转化为女巫 |

消息格式为 `[VillagerEvents] <事件描述> | <维度> | X, Y, Z`。消息区分幼年、傻子、无业成年和有职业成年村民，命名村民显示为 `“名称”（身份）`。
