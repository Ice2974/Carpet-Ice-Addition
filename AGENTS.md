# Agent 工程规则

仅记录技术约束、修改边界和验证要求。项目事实以 `docs/` 和当前源码为准，不在此维护项目状态、规则清单、版本清单或发布信息。

## 工作原则

- 修改前先读相关源码、配置和文档，不凭文件名推断实现。仅在任务明确要求参考第三方源码、外部资料或指定实现时查看 `references/`，不主动扫描、引用或修改。
- 自维护源码（含测试）、构建脚本、工作流和配置的说明性注释默认用中文。保留代码标识符、命令、字面量、Javadoc 标签、预处理语法、工具标记、第三方版权与许可证声明及生成文件原注释。
- 无关问题先不修复，与实现范围、版本差异、第三方来源、兼容性或验证结果的不确定项一起列入回复的“待人工确认项”。

## 固定标识与目录职责

除非明确要求重命名，保持以下标识不变。

| 标识类型 | 固定值 |
| - | - |
| Display Name / 项目名称 | `Carpet Ice Addition` |
| Mod ID | `carpet-ice-addition` |
| Java Package | `com.ice2974.carpeticeaddition` |
| Maven Group | `com.ice2974` |
| 主入口类（各平台共用） | `com.ice2974.carpeticeaddition.CarpetIceAdditionMod` |
| 规则分类内部名 | `CarpetIceAddition`（对应翻译键 `carpet.category.CarpetIceAddition`，显示值 `Ice`） |
| 资源 namespace | `carpet-ice-addition`（assets 路径 `assets/carpet-ice-addition/`） |
| Mixin package | `com.ice2974.carpeticeaddition.mixins` |
| Mixin 配置命名 | `carpet-ice-addition-mcXXXX.mixins.json`（`mcXXXX` 为平台版本后缀） |
| GitHub 仓库 | `Ice2974/Carpet-Ice-Addition` |

根 `gradle.properties` 是 `mod_id`、`mod_name`、`maven_group`、`archives_base_name` 的唯一来源。变更时同步所有 `fabric.mod.json`、各平台入口的 `MOD_ID` / `MOD_NAME`、语言文件和 Mixin 配置。规则分类与翻译键同步修改。勿强行统一平台 `compatibilityLevel`（`JAVA_21` / `JAVA_25`）。

| 路径 | 职责 |
| --- | --- |
| `versions/mainProject` | 唯一声明 core 平台项目名，决定主源码基准和共享测试归属 |
| 根 `src/main/java` | 唯一共享 Java 主源码树，只放 Java |
| 根 `src/main/resources` | 唯一共享资源目录，含图标、中英文语言文件和现代格式配方，不放 `fabric.mod.json` 或内置包 `pack.mcmeta` |
| `versions/<MC 版本>/` | 平台 `gradle.properties`、本地资源（含上述元数据和配方覆盖）、非 core Java override |
| `versions/<core>/src/test/java` | 共享单元测试，仅 core 编译执行。各平台 test 源集只读本地目录，禁止经 preprocess 传播，版本专属测试须单独规划接线 |

## 源码与跨版本开发

- 根源码保持 main 态，未经预处理即可按 core 编译。非主版本代码放在条件分支内，以 `//$$ ` 开头。预处理指令（如 `//#if MC`、`//#endif`、`//#disable-remap`）不加该前缀。
- 宏仅用于单处 ≤10 行且不改 Mixin 注入 descriptor 的差异。优先用宏、平台 override 或版本图 mapping 处理兼容性，避免运行期判断版本字符串。
- 非 core 的 `src/main/java` 同路径整文件替换继承结果，异路径追加。本平台直接编译，向后继平台传播时经预处理，文件内禁用预处理指令。core 本地 Java 主源码不参与编译。
- 仅在自动映射无法表达时补充 `versions/mapping-<a>-<b>.txt`。禁止把根 src 注册成独立子项目或把 Java 源根下移到包目录。

### Mixin

- 修改前检查根与各平台源码。每个 Mixin 只保留一份手写源码，禁止同名平台副本。注入目标结构、方法签名、AI 拓扑或 `@At` 等差异需要不同入口时，独立命名、按版本注册，共用 helper。
- 包装调用优先用 `@WrapOperation` 并通过 `original.call(...)` 延续调用链。只改结果用 `@ModifyExpressionValue`，只控制 void 调用用 `@WrapWithCondition`。仅其他方式无法满足时用 `@Redirect`，并注释原因。
- 仅在 `gradle/mixins/registry.json` 维护成员、版本条件和优先级。除非明确要求，保持 `required=true`。根与平台资源树禁止手写或跟踪 `*.mixins.json`。
- 各平台由 `generateMixinConfig` 生成 `build/generated/mixinConfig/<mixin_config>`，仅通过任务输出接入 `processResources` 和 `sourcesJar`，禁止注册为资源源目录。

## 构建与版本管理

- `settings.json` 是支持版本的唯一来源。`settings.gradle` 动态注册根子项目，`versions/` 子目录与注册表严格一致。禁止手写 include 清单、平台独立构建脚本及额外共享目录。
- 新平台按版本升序登记，创建平台目录、配置和资源，在根 `build.gradle` 的 preprocess 图中用 `createNode` 建节点、`link` 相邻版本并新建边 mapping 文件。
- 平台依赖版本、`pack_format` 等只写平台配置，禁止回填根配置。共通逻辑放根 `common.gradle`，按平台 `loom_plugin`（完整 `id:version`）应用插件并与 `jar_task` 匹配。根 `build.gradle` 的 plugins 块用单引号字面量逐行声明 Loom 坐标及 `apply false`，集合须与全部平台完全一致。
- 资源源目录固定为平台本地、根共享两层，禁用 `extra_resource_dirs`。`processResources` 和 `sourcesJar` 用 `DuplicatesStrategy.EXCLUDE` 保证本地优先。根 `build.gradle` 的 `expectedRootResourceCollisions` 必须逐平台精确登记碰撞路径，无碰撞也需登记空集。
- 未经全量验证保持 `org.gradle.parallel=false`，避免 Gradle 9 跨项目解析锁冲突。
- `mixin_config` 和 `mcXXXX` 仅用于运行时兼容，不用于识别项目、源码、预处理或发布平台。发布文件名由 `settings.json`、平台 `release_minecraft_range` 和根 `mod_version` 精确派生并与产物核对。遇历史 `mcXXXX` 注册表或 `versions/platform-mcXXXX/` 布局必须拒绝发布。

## 功能修改

新增或调整功能时，检查根入口及注册宏、受影响的平台 override、翻译提供类、中英文语言文件、相关 Mixin、helper 和 registry 的成员、版本条件与优先级。同步更新表中两份文档（均在 `docs/`）。

| 类型 | 专项检查 | 文档 |
| --- | --- | --- |
| 规则 | 定义、分类、版本门控、配置类 | `rules.md`、`rules_en.md` |
| 命令 | 注册与实现、权限及 COMMAND 规则、命令树刷新、反馈与错误、配置持久化 | `commands.md`、`commands_en.md` |
| 记录器 | `registerLoggers()`、注册与显示、内部名、默认与可选 options、事件触发、HUD 更新、订阅快判 | `loggers.md`、`loggers_en.md` |

- 所有规则字段仅在 `settings.CarpetIceAdditionSettings` 声明，版本差异用 `//#if MC` 门控。缓存、状态机、校验器和 helper 放 `rules/`，避免 `settings/` 直接依赖 `CommandSourceStack` 等运行期类型。
- 中文规则名用 `.name`，英文默认显示内部名，不加英文 `.name`。中英文介绍用 `.desc`，游戏内句末无句号，文档介绍与之相同并加句号（注解除外）。两份规则文档均按内部名升序排列。
- 记录器指 Carpet `/log` 的玩家订阅输出，禁止另建 `/log` 命令。高频记录器或事件路径先检查订阅者或加速字段，再组装文本、扫描世界或遍历实体。

## 运行期规范

- 允许客户端配合的功能，未安装本 Mod 的客户端仍须能加入服务器。
- 玩家可见的自定义翻译键先用 `translation/TranslationFormatUtil.java` 或同目录工具在服务端解析、格式化，再应用样式并发送 literal 文本。仅原版客户端必有的键可直接用 `Text.translatable` 或 `Component.translatable`。
- 翻译由 `CarpetIceAdditionMod.canHasTranslations(lang)` 委托 `CarpetIceAdditionTranslations` 加载。只维护 `src/main/resources/assets/carpet-ice-addition/lang/` 的 `zh_cn.json` 和 `en_us.json`，不在 Java 重复登记或硬编码长文本。
- 存档专属、依赖世界状态或坐标的配置放当前存档目录，通用配置放全局 `config/`。读取失败记日志并回退默认值，写入失败记日志并向命令执行者明确报错。
- 操作、命令失败或兼容性阻断可记 debug / warn。高频路径禁止逐 tick 输出，正常操作避免大量 info，日志不得包含玩家隐私、服务器敏感路径或无关环境信息。

## 第三方来源与许可证

- `LICENSE` 仅描述项目授权。第三方工具、来源、许可证、设计灵感、致谢及参考、移植、重写说明集中维护在 `THIRD_PARTY_NOTICES.md`，规则和命令文档只写功能。
- 增删或调整第三方相关实现时检查上述声明和 `README*.md` 致谢，直接更新相关来源声明，确保与代码、语言文件一致。许可证、派生关系、NOTICE 充分性或原许可证保留要求不明确时，保留声明并列入“待人工确认项”。

## 构建与验证

默认使用仓库 Gradle Wrapper，Windows 优先用 `.\gradlew.bat`。由 Java Toolchain 选择 JDK，禁止手动切换 `JAVA_HOME` 或向仓库写入本机 JDK 绝对路径。

| 变更 | 验证要求 |
| --- | --- |
| 仅 Markdown | 至少运行 `git diff --check` |
| Java 业务逻辑 | 先运行 `git diff --check`，再编译受影响模块，根源码或公共逻辑优先全平台 `.\gradlew.bat compileJava`，随后运行 core 测试 `.\gradlew.bat :1.21.11:test`（版本取自 `versions/mainProject`） |
| mapping / 共通构建逻辑 | mapping 变更须全量编译受影响平台。共通逻辑须覆盖 Mojmap layered remap 和免混淆 plain 两种 Loom 形态 |
| Mixin、注入点或 registry | 先编译，再运行 `.\gradlew.bat verifyMixinConfigs` |
| 内置资源包、配方或平台元数据 | `.\gradlew.bat verifyFabricModJson verifyCraftableCoralBlocksJars verifyCalciteFromDripstoneBlockJars` |
| 全项目集成、生命周期或发布工作流 | `.\gradlew.bat build` |
| 发布解析 | 全量 build 后运行 `python scripts/verify_publish_resolver.py`。测试须从 workflow 机械提取布局和资产归属的生产逻辑，标记缺失或重复时必须失败 |

- 隔离无头服务端测试遵循 `tools/ingame-test/README.md`，临时数据放 `.tmp/ingame-test/`。结果只覆盖服务端逻辑、世界与持久化状态、日志和协议发包。图形渲染、交互与体感由用户验收，回复中简列范围和步骤。
- 环境限制导致验证无法运行时，说明未验证内容、原因和风险。

## 默认修改边界

除非任务明确要求，不修改 `README.md`、`README_en.md`、`.gitignore`、`AGENTS.md`、许可证或发布平台元数据。
