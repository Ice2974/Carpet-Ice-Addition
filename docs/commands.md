## 命令列表

| 命令 | 相关规则 | 说明 |
| - | - | - |
| `/killitem` | `commandKillItem` | 清理掉落物，并管理清理黑名单与命名掉落物配置。 |
| `/machineStatus` | `commandMachineStatus` | 查询生电机器当前状态，需要手动保存机器关机时的基准方块状态。 |
| `/netherPortalCreationController` | `commandNetherPortalCreationController` | 控制实体穿过下界传送门时在目标维度创建新传送门的模式与黑白名单。 |
| `/weakload` | `commandWeakload` | 持久化弱加载指定区块，维持计划刻与方块实体刻而不处理实体刻。 |

## /killitem

### 相关规则

`commandKillItem`

### 指令语法

| 指令 | 作用 |
| - | - |
| `/killitem range <radius>` | 以执行命令的玩家为中心，清理当前维度指定半径内的掉落物 |
| `/killitem dimension <dimension>` | 清理指定维度中的掉落物 |
| `/killitem all` | 清理所有已加载维度中的掉落物 |
| `/killitem detail <resultId> <page>` | 查看缓存的清理明细分页，通常由清理结果中的 `[展开]`、`[上一页]`、`[下一页]` 触发，不会重新清理物品 |
| `/killitem config blacklist` | 显示当前物品黑名单 |
| `/killitem config blacklist add <item>` | 将指定物品加入黑名单 |
| `/killitem config blacklist remove <item>` | 将指定物品移出黑名单 |
| `/killitem config blacklist clear` | 清空黑名单 |
| `/killitem config clearNamedItems` | 显示是否清理命名掉落物 |
| `/killitem config clearNamedItems <true\|false>` | 设置是否清理命名掉落物 |

### 参数说明

| 参数 | 说明 | 示例 |
| - | - | - |
| `<radius>` | 清理半径，只对 `/killitem range` 生效 | `64` |
| `<dimension>` | 维度注册表 ID | `minecraft:overworld`、`minecraft:the_nether`、`minecraft:the_end` |
| `<resultId>` | 清理明细缓存 ID，由清理结果中的点击按钮自动提供 | `a1b2c3...` |
| `<page>` | 清理明细页码，小于 1 时按第 1 页处理，超过末页时按最后一页处理 | `1` |
| `<item>` | 物品注册表 ID | `minecraft:diamond`、`minecraft:netherite_ingot` |
| `<true\|false>` | 布尔值开关 | `true`、`false` |

### 行为说明

- 清理结果会以多行摘要显示实体数、物品数和最多 5 类物品明细；如果明细超过 5 类，玩家聊天反馈会显示 `[展开]`，点击后通过 `/killitem detail <resultId> <page>` 查看缓存的完整分页明细，不会重新执行 `/killitem all`、`/killitem dimension` 或 `/killitem range`。
- 清理明细缓存约 10 分钟后过期，过期后需要重新执行清理命令。控制台、命令方块和 RCON 执行清理命令时只显示普通截断摘要，不生成可点击展开按钮。
- 配置读取失败时暂用默认值，并拒绝后续配置写入，以免覆盖原有黑名单和设置；修复配置文件后需重启服务器或重新进入该存档。

## /machineStatus

### 相关规则

`commandMachineStatus`
`machineStatusRollbackWarning`

### 指令语法

| 指令 | 作用 |
| - | - |
| `/machineStatus add <dimension> <pos> <name>` | 新增机器记录，并将目标方块当前位置的当前状态保存为关机状态 |
| `/machineStatus remove <name>` | 删除指定机器记录 |
| `/machineStatus rename <name> <newName>` | 重命名指定机器记录 |
| `/machineStatus update <name>` | 使用记录位置当前的方块状态更新保存的关机状态 |
| `/machineStatus move <name> <dimension> <pos>` | 将机器目标移动到新位置，并把该方块当前状态保存为新的关机状态 |
| `/machineStatus list` | 列出所有机器及其当前状态 |
| `/machineStatus list running` | 只列出当前方块状态与保存关机状态不同、但方块类型未变化的机器 |
| `/machineStatus list stopped` | 只列出当前方块状态与保存关机状态完全一致的机器 |
| `/machineStatus list invalid` | 只列出状态异常的机器，例如维度不存在、保存状态无效或方块类型变化 |
| `/machineStatus list unloaded` | 只列出目标区块当前未加载的机器 |
| `/machineStatus info <name>` | 查看指定机器的详细信息 |

### 参数说明

| 参数 | 说明 | 示例 |
| - | - | - |
| `<dimension>` | 维度注册表 ID | `minecraft:overworld`、`minecraft:the_nether`、`minecraft:the_end` |
| `<pos>` | 目标方块坐标 | `100 64 -20` |
| `<name>` | 必须唯一的机器名称。符合 Brigadier 未加引号单 token 规则的名称可直接输入（包括 `-`、`_`、`.`、`+`）；中文、空格或其他无法作为未加引号单 token 解析的名称必须使用双引号 | `ironFarm`、`farm-1.2+test`、`"刷铁机"`、`"猪灵交易所"`、`"地狱门 开关"` |

### 状态说明

| 状态 | 说明 |
| - | - |
| `异常` | 维度不存在、保存的方块状态无法解析、目标方块类型变化，或当前状态已无法安全比较 |
| `运行中` | 目标区块已加载、可以读取当前方块状态、方块类型未变化，但当前状态与保存的关机状态不同 |
| `关机` | 目标区块已加载，且当前方块状态与保存的关机状态完全一致 |
| `未加载` | 维度存在，但目标区块尚未完成加载；命令不会强制加载区块，也不会等待正在加载的区块 |

### 行为说明

- 机器配置读取失败时暂用空记录，并拒绝后续记录修改，以免覆盖原有数据；修复配置文件后需重启服务器或重新进入该存档。
- 如需在聊天栏实时接收已登记机器的状态变化通知，可订阅 `/log machineStatus`，详见 [记录器文档](loggers.md#machinestatus)。

## /netherPortalCreationController

### 相关规则

`commandNetherPortalCreationController`

### 指令语法

| 指令 | 作用 |
| - | - |
| `/netherPortalCreationController mode vanilla` | 将控制模式设为 `vanilla`（恢复原版行为） |
| `/netherPortalCreationController mode whitelist` | 将控制模式设为 `whitelist`（白名单模式） |
| `/netherPortalCreationController mode blacklist` | 将控制模式设为 `blacklist`（黑名单模式） |
| `/netherPortalCreationController whitelist [list]` | 查看当前白名单条目数量与列表（省略 `list` 时与 `/netherPortalCreationController whitelist list` 等效） |
| `/netherPortalCreationController whitelist add <entity>` | 将指定实体类型加入白名单 |
| `/netherPortalCreationController whitelist remove <entity>` | 将指定实体类型移出白名单 |
| `/netherPortalCreationController whitelist clear` | 清空白名单 |
| `/netherPortalCreationController blacklist [list]` | 查看当前黑名单条目数量与列表（省略 `list` 时与 `/netherPortalCreationController blacklist list` 等效） |
| `/netherPortalCreationController blacklist add <entity>` | 将指定实体类型加入黑名单 |
| `/netherPortalCreationController blacklist remove <entity>` | 将指定实体类型移出黑名单 |
| `/netherPortalCreationController blacklist clear` | 清空黑名单 |

### 参数说明

| 参数 | 说明 | 示例 |
| - | - | - |
| `<entity>` | 实体类型注册表 ID（支持省略 `minecraft:` 前缀，包含 `minecraft:player`，不支持 `#tag` 或实体选择器）；`add` 校验存在于注册表，`remove` 允许移除已存在于当前名单中的合法资源 ID | `minecraft:player`、`zombie`、`minecraft:item` |

### 行为说明

- 仅控制实体穿过下界传送门时在目标维度生成新传送门的行为；目标维度已存在可用传送门时仍正常传送，在当前维度直接点火激活黑曜石框架不受影响。
- `/netherPortalCreationController whitelist [list]` 与 `/netherPortalCreationController blacklist [list]` 仅输出对应名单的条目数量与内容（按配置记录顺序以 `, ` 拼接，空名单显示为 `无`），不附带当前 `mode` 或写保护状态提示；省略 `list` 与带 `list` 写法完全等效。
- 默认模式为 `vanilla`，白名单与黑名单默认均为空：`vanilla` 保持原版行为；`whitelist` 仅允许白名单内实体建门（白名单为空时禁止所有实体建门）；`blacklist` 仅禁止黑名单内实体建门（黑名单为空时允许所有实体建门）。
- 配置按存档独立保存在世界目录下的 `carpet-ice-addition/nether_portal_creation_controller.json` 中（不同存档相互独立），在首次通过命令修改配置时创建。
- 加载存档时若遇到 JSON 损坏或非法 `mode` 值，会记录错误日志并进入写保护模式，暂按 `vanilla` 模式与空名单运行并拒绝后续命令写入，直到人工修复配置文件并重启服务器或重新进入该存档。

## /weakload

### 相关规则

`commandWeakload`

### 指令语法

| 指令 | 作用 |
| - | - |
| `/weakload add <from> [<to>]` | 将指定区块（或区块范围）标记为弱加载 |
| `/weakload remove <from> [<to>]` | 移除指定区块（或区块范围）的弱加载 |
| `/weakload remove all` | 移除当前维度中所有弱加载的区块 |
| `/weakload query [<pos>]` | 查询当前维度中被本命令标记为弱加载的区块 |

### 参数说明

| 参数 | 说明 | 示例 |
| - | - | - |
| `<from>` | 起始方块列坐标（只有 X 与 Z），省略 `<to>` 时只操作所在区块 | `100 -200` |
| `<to>` | 结束方块列坐标，与 `<from>` 共同组成矩形区块范围 | `200 -100` |
| `<pos>` | 要查询的方块列坐标，省略时列出当前维度全部弱加载区块 | `0 0` |

### 行为说明

- 命令语法、坐标解释、范围限制（单次最多 256 个区块、坐标须在 -30000000 到 29999999 之间）与原版 `/forceload` 保持一致，操作的是命令来源所在维度。
- 玩家、`/forceload` 等更强加载来源存在时按原版规则自然提供更高加载等级，强来源消失后区块自动回落到弱加载。
- 弱加载记录保存在世界目录下的 `carpet-ice-addition/weakload.json` 中，服务器重启或单人世界重新进入后自动恢复；维度暂时不存在时其记录保留，不会因其他维度的变更被删除。
- 数据文件损坏时，原文件会被重命名为 `weakload.json.corrupt` 后从空记录继续；若无法完成重命名，数据将进入保护模式并拒绝后续变更，需修复存档文件后重启服务器。
