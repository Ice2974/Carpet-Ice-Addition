# 命令列表

以下命令的权限规则默认为 `ops`。`<参数>` 必填，`[参数]` 可选，`|` 表示任选其一。

## /killitem

权限规则为 `commandKillItem`。黑名单中的物品不会被清理。

| 命令 | 作用 |
| --- | --- |
| `/killitem range <radius>` | 清理当前维度内以玩家为中心、指定半径内的掉落物，如 `/killitem range 64` |
| `/killitem dimension <dimension>` | 清理指定维度，如 `minecraft:the_nether` |
| `/killitem all` | 清理所有已加载维度 |
| `/killitem detail <resultId> <page>` | 查看缓存明细，页码越界时显示首页或末页 |
| `/killitem config blacklist` | 查看黑名单 |
| `/killitem config blacklist <add\|remove> <item>` | 添加或移除物品，如 `minecraft:diamond` |
| `/killitem config blacklist clear` | 清空黑名单 |
| `/killitem config clearNamedItems [true\|false]` | 查看或设置是否清理命名掉落物 |

摘要显示实体数、物品总数和最多 5 类物品。超过 5 类时，玩家可点击 `[展开]` 翻页，按钮自动填入结果 ID。明细缓存约 10 分钟，翻页不会再次清理。控制台、命令方块和 RCON 仅显示摘要。

## /machineStatus

权限规则为 `commandMachineStatus`，另有 `machineStatusRollbackWarning`。订阅[状态通知](loggers.md#machinestatus)可在聊天栏查看变化。

**请在机器关机时执行 `add`、`move` 或 `update`**，这些操作会将目标方块的当前状态保存为关机基准。机器名须唯一，含中文或空格时用双引号。

```text
/machineStatus add minecraft:overworld 100 64 -20 "刷铁机"
```

| 命令 | 作用 |
| --- | --- |
| `/machineStatus add <dimension> <pos> <name>` | 登记机器 |
| `/machineStatus move <name> <dimension> <pos>` | 更换检测位置 |
| `/machineStatus update <name>` | 更新关机基准 |
| `/machineStatus rename <name> <newName>` | 重命名 |
| `/machineStatus remove <name>` | 删除记录 |
| `/machineStatus info <name>` | 查看详情 |
| `/machineStatus list [状态]` | 列出全部机器或按以下状态筛选 |

| 筛选值 | 状态 | 判断依据 |
| --- | --- | --- |
| `running` | 运行中 | 方块类型相同，状态与基准不同 |
| `stopped` | 关机 | 方块状态与基准完全一致 |
| `invalid` | 异常 | 维度不存在、基准无效、方块类型改变或无法安全比较 |
| `unloaded` | 未加载 | 目标区块尚未加载完成，命令不会强制加载或等待 |

## /netherPortalCreationController

权限规则为 `commandNetherPortalCreationController`。仅控制穿门时能否在目标维度新建下界门，不影响使用已有传送门或点火激活框架。

| 命令 | 作用 |
| --- | --- |
| `/netherPortalCreationController mode vanilla` | 恢复原版行为（默认） |
| `/netherPortalCreationController mode whitelist` | 仅允许白名单内的实体建门，空名单禁止全部 |
| `/netherPortalCreationController mode blacklist` | 禁止黑名单内的实体建门，空名单允许全部 |
| `/netherPortalCreationController <名单> [list]` | 查看条目数量和内容 |
| `/netherPortalCreationController <名单> <add\|remove> <entity>` | 添加或移除实体类型 |
| `/netherPortalCreationController <名单> clear` | 清空指定名单 |

`<名单>` 填 `whitelist` 或 `blacklist`，默认均为空。`<entity>` 使用实体类型 ID，如 `minecraft:player` 或 `zombie`，不支持标签或选择器。添加时须已注册，移除时可指定名单中已失效但格式合法的 ID。

首次修改时，配置写入存档目录下的 `carpet-ice-addition/nether_portal_creation_controller.json`。

## 配置读取失败

对应命令会暂停写入。掉落物清理使用默认配置，机器列表暂为空，传送门控制回退到 `vanilla` 和空名单。修复对应文件后，重启服务器或重新进入存档。
