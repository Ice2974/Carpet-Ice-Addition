# Carpet Ice Addition 游戏内自动化测试工具

独立于正式模组源码、Gradle 构建配置与发布产物的无头游戏内自动化测试运行器。通过复用既有 Loom `runServer` 启动隔离测试服，结合 **RCON + 进程日志采集 + 可选无头原版客户端**，使开发者与 Agent 能够自动执行游戏内场景并验证实际模组行为。

---

## 1. 环境依赖

- **基础运行器（必选）**：
  - Python `3.10+`（仅使用 Python 标准库，无 `pip` 第三方依赖）
  - JDK `25` 与仓库自带 Gradle Wrapper（复用目标平台的 Loom `runServer` 缓存与依赖）
- **无头原版客户端（独立可选，仅在用例声明 `requires_client=True` 时启用）**：
  - Node.js 与 `npm`
  - 协议桥接依赖锁定在 `tools/ingame-test/client-bridge/package.json` 与 `package-lock.json`（当前精确锁定 `minecraft-protocol@1.68.0`）
  - 首次运行需客户端的用例时，工具会自动通过 `npm ci --omit=dev` 将依赖安装至已被 `.gitignore` 忽略的 `.tmp/ingame-test/node-deps/`，不在仓库跟踪目录内生成 `node_modules/`

---

## 2. 网络与环境隔离

- **参数校验与目录隔离**：运行器在创建任何目录前先按被测仓库 `settings.json` 白名单校验 `--mc-version`（拒绝路径分隔符、`..` 或未登记版本）；随后在 `.tmp/ingame-test/` 下通过 `tempfile.mkdtemp()` 原子创建本次运行独占目录并写入所有权标记，不污染 `versions/*/run/` 或任何外部存档。
- **递归删除保护**：退出自动清理 `server/` 前强制校验真实路径严格位于 `.tmp/ingame-test/` 内、路径链及子树中不存在任何符号链接或 Windows junction，且本次运行所有权标记匹配；任一条件无法确认安全时直接拒绝删除并告警。
- **并发隔离与限制**：
  - 同秒内并发启动多个运行实例各自持有独占 `mkdtemp` 运行目录与独立报告目录，互不覆盖；共享 `.tmp/ingame-test/node-deps/` 通过跨进程独占文件锁 + 双重检查保护冷启动 `npm ci` 安装。
  - **并发限制**：并发运行时不要将多个进程指向同一个 `--report-dir`；针对同一 `--target-repo` 并发触发 Gradle 导出时会受 Gradle 项目锁串行排队，且本机端口/内存受限，不建议无节制高频并发压测同一工作区。
- **网络回环隔离**：隔离 `server.properties` 强制限定 `server-ip=127.0.0.1`、动态分配空闲端口与随机一次性 `rcon.password`，并显式关闭 `enable-query`、`enable-status`、`enable-jmx-monitoring`、`management-server-enabled`、`accepts-transfers` 与广播选项；同时设置 `pause-when-empty-seconds=0` 避免空服暂停游戏刻。RCON 客户端与无头客户端均强制校验目标主机为本机回环地址（`127.0.0.1` / `localhost` / `::1`）。
- `--target-repo` 仅以只读源码方式调用目标仓库的 Gradle 导出任务（写入其已忽略的 `build/` 缓存），不修改目标仓库源码或 Git 状态。

---

## 3. CLI 参数与退出码

入口脚本：`tools/ingame-test/run_tests.py`

| 参数 | 默认值 | 说明 |
| - | - | - |
| `--mc-version` | `1.21.11` | 目标 Minecraft 平台名（对应 `settings.json` 条目） |
| `--suite` | `core_smoke` | 要执行的测试套件名（对应 `tools/ingame-test/suites/<name>.py`） |
| `--case` | 空（全部） | 逗号分隔的用例 ID 过滤列表（如 `MS-01,MS-05`） |
| `--include-negative` | 关闭 | 启用套件中的受控反向验证用例（`expect_failure=True`） |
| `--target-repo` | 工具所在仓库根 | 指定被测仓库路径，便于在独立 worktree 中验收其他工作区实现 |
| `--report-dir` | `.tmp/ingame-test/<run-id>/report` | 自定义 `report.json` 与 `report.md` 输出目录 |
| `--keep-workdir` | 关闭 | 结束后保留 `.tmp/ingame-test/<run-id>/server/` 隔离存档供排查 |
| `--startup-timeout` | `120` | 无头服务端就绪等待超时（秒） |
| `--launch-spec` | 空 | 复用 schema v3 的 `launch-spec.json`，校验版本、工作树与平台目录、classpath、Git 指纹、构建输入及类与资源文件的相对路径和内容。旧规格、指纹变化或无法获取 Git 指纹时，去掉该参数重新导出并运行 |

**进程退出码与报告状态约定**：
- `0`（`PASSED`）：全部选中用例均已执行且全部通过（正向 `PASS` + 受控反向 `PASS:NEG`），且最终服务端存活与 RCON 探针检查通过。
- `1`（`FAILED`）：基础设施正常（服务端存活且 RCON 通道正常），但存在实际测试失败（`FAIL`，含 `negative_false_pass`）或用例级异常（`ERROR`，如 RCON 本地命令超长/参数校验错误 `rcon_validation_error`、未预期用例异常或普通清理异常）；此类异常在清理成功后继续执行后续用例。
- `2`（`INFRA_ERROR`）：基础设施错误，包括参数/版本白名单校验失败、套件加载失败、Gradle 导出失败、无头客户端初始化失败、服务端启动超时或失败、运行期间或最终探针检测到服务端意外退出（`server_exited`），以及服务端仍存活但发生 RCON 传输断连/超时（`rcon_transport_error`）或协议/认证故障（`rcon_protocol_error`）；发生后中止执行并将剩余未执行用例明确记为 `NOT_RUN`。
- `130`（`INFRA_ERROR`）：运行器收到外部中断信号（`SIGINT` / `SIGTERM` / `SIGBREAK`），已输出错误报告并完成进程清理。

---

## 4. 执行示例

在工具所在仓库根目录运行：

```powershell
# 1. 运行基础命令运行器自检（纯 RCON + 日志，不启用无头客户端）
python tools/ingame-test/run_tests.py --mc-version 1.21.11 --suite core_smoke --include-negative

# 2. 直接对当前仓库运行 machineStatus Logger 完整验收（MS-01~MS-20 + NEG-01~NEG-04）
python tools/ingame-test/run_tests.py `
  --mc-version 1.21.11 `
  --suite machine_status_logger `
  --include-negative

# 3. 仅复现单个或多个指定用例并保留临时服务端目录（跨工作区验收其他分支时可附加 --target-repo <path>）
python tools/ingame-test/run_tests.py `
  --mc-version 1.21.11 `
  --suite machine_status_logger `
  --case MS-05,MS-20 `
  --keep-workdir

# 4. 运行测试框架自身的轻量回归单元测试（无需启动 Minecraft 服务端）
python -B -m unittest discover -s tools/ingame-test/tests -v
```

### 套件索引

用 `--suite` 指定套件。用例 ID 和适用版本见对应模块，可用 `--case` 选跑单项。

```powershell
python tools/ingame-test/run_tests.py --mc-version 1.21.11 --suite kill_item --case KILL-ITEM-04
```

| 套件 | 覆盖范围 |
| - | - |
| [`beacons_and_frosted_ice`](suites/beacons_and_frosted_ice.py) | 信标遮挡、挖掘与霜冰采集 |
| [`block_generation`](suites/block_generation.py) | 气泡柱生成凝灰岩与间歇泉生成朱砂 |
| [`calcite_and_coral_recipes`](suites/calcite_and_coral_recipes.py) | 方解石切制与珊瑚块合成 |
| [`copper_and_sculk`](suites/copper_and_sculk.py) | 铜氧化与羊毛抑制幽匿蔓延 |
| [`core_smoke`](suites/core_smoke.py) | 基础命令、世界状态与重启自检 |
| [`crafter_and_jukebox`](suites/crafter_and_jukebox.py) | 背压合成器与唱片世界事件 |
| [`dimension_mechanics`](suites/dimension_mechanics.py) | 末地平台、异维度点门与下落方块复制 |
| [`fake_players`](suites/fake_players.py) | 假人 Tab 显示名与荆棘反伤 |
| [`fluid_tick_delay`](suites/fluid_tick_delay.py) | 水与岩浆流动时序 |
| [`growth_and_decay`](suites/growth_and_decay.py) | 紫水晶和海带生长与菌岩退化 |
| [`ice_and_snow_recipes`](suites/ice_and_snow_recipes.py) | 冰块合成与雪砖切制 |
| [`item_frames`](suites/item_frames.py) | 展示框固定与隐形 |
| [`kill_item`](suites/kill_item.py) | 掉落物清理 |
| [`legacy_fixes`](suites/legacy_fixes.py) | 1.21.1 切石机丢弃与单人退出 |
| [`login_easter_egg`](suites/login_easter_egg.py) | Kris 与 Susie 登录彩蛋 |
| [`machine_status_command`](suites/machine_status_command.py) | 机器管理权限、保存失败与默认订阅 |
| [`machine_status_logger`](suites/machine_status_logger.py) | 机器状态通知、命令权限及持久化 |
| [`mining_and_text`](suites/mining_and_text.py) | 空中挖掘与非法文本字符 |
| [`mob_spawning`](suites/mob_spawning.py) | 刷怪笼、海底废墟与持矛生物生成 |
| [`naming_and_anvils`](suites/naming_and_anvils.py) | 重复命名、游商计时与铁砧损伤 |
| [`nether_portal_control`](suites/nether_portal_control.py) | 下界门创建控制 |
| [`rollback_warning`](suites/rollback_warning.py) | 机器状态回档警告 |
| [`survival_protection`](suites/survival_protection.py) | 金苹果效果、虚空图腾与驯服生物保护 |
| [`tridents`](suites/tridents.py) | 三叉戟穿刺、消失与强化 |
| [`village_mechanics`](suites/village_mechanics.py) | 村民交易、铁傀儡召唤与掉落 |
| [`villager_events`](suites/villager_events.py) | 村民事件记录器 |
| [`warden_and_phantoms`](suites/warden_and_phantoms.py) | 监守者仇恨、音波掉落与幻翼预警 |
| [`water_and_magma`](suites/water_and_magma.py) | 含水方块、无限水与岩浆块 |

---

## 5. 测试用例编写方式

在 `tools/ingame-test/suites/` 下新增模块并导出 `SUITE = SuiteRegistry(...)`：

```python
from harness.assertions import assert_equal
from harness.runner import SuiteRegistry, TestContext

SUITE = SuiteRegistry(
    name="example_suite",
    description="示例套件",
    manual_only_notes=["真实图形客户端渲染与交互手感需人工实机验收。"],
)

@SUITE.case("EX-01", title="基础命令与世界状态检查", tags=("example",))
def test_basic(ctx: TestContext) -> None:
    pos = ctx.alloc_pos()
    ctx.set_block(pos, "minecraft:stone")
    ctx.assert_block(pos, "minecraft:stone")

@SUITE.case(
    "EX-NEG-01",
    title="受控反向验证示例",
    expect_failure=True,
    expected_error_substring="值不相等",
)
def test_negative(ctx: TestContext) -> None:
    assert_equal(1, 2)
```

- **用例隔离**：`ctx.alloc_pos()` 自动分配互不重叠的坐标并强加载所在区块；每条用例结束时无论成败均自动执行 `teardown()` 清理订阅、OP、测试机器、Carpet 规则、临时方块与 `/forceload`。
- **受控反向验证**：设置 `expect_failure=True` 时建议同时指定 `expected_error_substring`，确保仅在命中预期失败原因时记为 `PASS:NEG`，防止前置配置错误伪装通过。

---

## 6. 断言接口、游戏刻控制与无头客户端

### 6.1 四通道断言接口

- **命令反馈**：`ctx.rcon(cmd)`、`assert_contains`、`assert_not_contains`、`assert_equal`（注意原版 `RconConsoleSource` 对多条 `sendSuccess` 不自动插换行）。
- **Brigadier 执行结果**：`ctx.exec_result(cmd)` 返回 `CommandOutcome(command, feedback, success, result)`；`ctx.rcon_expect_success(cmd, expected_result=...)` 断言 `success == 1` 与精确整型返回值。
- **真实世界与落盘状态**：`ctx.check_block(pos, pred, dimension=...)`、`ctx.assert_block(...)`、`ctx.read_world_json(relative_path)`。
- **异步输出（日志与可选玩家包）**：
  - 服务端日志：`ctx.assert_no_server_errors(since_mark=...)`（正常用例结束时自动执行）。
  - 玩家协议包（仅启用无头客户端时）：`player.mark()`、`player.expect_messages_since(mark, count)`、`player.expect_single_chat_since(mark)`、`player.assert_no_chat_since(mark)`、`player.wait_chat_contains(substr, since_mark=...)`、`msg.assert_segment_colors([...])`、`msg.assert_no_untranslated_keys()`、`player.latest_tab_list()`。

### 6.2 游戏刻控制与排空屏障有效范围

- **实时游戏刻等待**：`ctx.wait_ticks(n)` 通过轮询 `/time query gametime` 确认服务端真实推进至少 `n` gt，不以墙钟估算替代游戏刻。
- **冻结与精确步进**：`with ctx.frozen_ticks(): ctx.step_ticks(n)` 通过 `/tick freeze` 与 `/tick step` 锁定精确刻序，退出时无论是否异常都会恢复 `/tick unfreeze`。
- **TCP FIFO 排空屏障（`ctx.sync_player(client, extra_ticks=1)`）有效范围**：
  - 在推进 `extra_ticks` 后由主线程向该玩家发送唯一 `tellraw` 标记并等待客户端收到该包。
  - **可保证的范围**：在 `tellraw` 执行前已由服务端主线程入队该玩家 TCP 连接的系统聊天包均已送达客户端，消除网络与缓冲竞态。
  - **不可替代的范围**：**不能**保证尚未到达触发刻的延迟或异步事件已完成（如红石灯 4 gt 熄灭延迟、活塞 2 gt 移动、区块延迟卸载、Carpet 假人异步 profile 查询）。此类场景必须先用 `wait_ticks` / `step_ticks` 或世界/实体状态轮询确认事件已完成，再调用 `sync_player` 执行静默或消息断言。

### 6.3 可选无头客户端启用方式

- 默认不加载任何客户端桥接；仅当本次选中的用例存在 `requires_client=True` 时，`run_tests.py` 自动初始化 `NodeProtocolClientManager`。
- 用例中通过 `player = ctx.connect_player("Alice", op=False)` 创建真实在线玩家（支持真实非 OP 权限、多玩家并发、`player.send_command(...)` 与真实 `player.disconnect()` / 重连）。
- 桥接脚本 `client-bridge/bridge.mjs` 仅实现离线登录保活、发送 `chat_command`、转发 `system_chat` / `playerlist_header` / `disconnect` 及主动断连 4 项最小职责，不模拟世界区块、实体或物理。

---

## 7. 报告位置与可追溯性

每次运行默认在 `.tmp/ingame-test/<run-id>/report/` 下生成 `report.json` 与 `report.md`（即使服务端启动失败、客户端初始化失败或收到中断信号也会写入结构化错误报告）。报告包含：
- 被测仓库（`target_repo`）完整路径、分支、基准 commit 完整 SHA 与提交标题、全部未提交文件清单及 `working_tree_sha256` 源码指纹；
- 启动规格溯源（`launch_spec`）：来源（`gradle_export` 或 `reused_launch_spec`）、规格文件路径、平台构建目录、构建输入与输出指纹及关键运行期依赖 JAR 摘要；
- 正向用例（`PASS`/`FAIL`/`ERROR`）与受控反向验证（`PASS:NEG` 对比真正失败）的分栏汇总；
- 失败定位上下文（失败通道、详情、最近命令历史、服务端日志切片与玩家聊天快照）；
- 显式分离的「未自动化 / 需人工实机验收清单」。

---

## 8. 已知局限性

1. **协议发包层不等于真实客户端渲染**：无头客户端仅能验证服务端不踢出无 Mod 客户端且发出的网络协议包文本、翻译与颜色字段正确；真实图形客户端的字体排版、CJK 换行、色彩视觉观感、`[i]` 悬停/点击交互与按键预测动画必须由人工实机验收。
2. **异步/延迟事件需显式推进刻序**：静默断言仅覆盖屏障发出前已同步完成或已显式等满游戏刻的窗口，无法自动感知未来刻才触发的异步行为。
3. **无头客户端协议支持**：`minecraft-protocol@1.68.0` 无法连接 `26.2`、`26.3` 和 `26.4.1`，这些版本的客户端用例暂无法运行。适用于这些版本的 RCON 与日志用例可独立运行。
4. **不替代低层性能微基准**：外部黑盒工具受进程与网络噪声影响，不替代 JUnit 微基准或严格无注入基线对照的实机 MSPT 压测。
