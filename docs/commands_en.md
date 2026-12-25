## Command List

| Command | Related Rule | Description |
| - | - | - |
| `/killitem` | `commandKillItem` | Clears item entities and manages the cleanup blacklist and named-item cleanup setting. |
| `/machineStatus` | `commandMachineStatus` | Checks the current status of technical machines. The baseline block state when each machine is shut down must be saved manually. |
| `/netherPortalCreationController` | `commandNetherPortalCreationController` | Controls which entity types can create a new portal in the target dimension when passing through a nether portal. |
| `/weakload` | `commandWeakload` | Marks chunks to stay weak loaded, keeping scheduled ticks and block entities running without entity ticking. |

## /killitem

### Related Rule

`commandKillItem`

### Command Syntax

| Command | Description |
| - | - |
| `/killitem range <radius>` | Clears item entities within the specified radius around the player executing the command in the current dimension |
| `/killitem dimension <dimension>` | Clears item entities in the specified dimension |
| `/killitem all` | Clears item entities in all loaded dimensions |
| `/killitem detail <resultId> <page>` | Shows cached cleanup details by page, usually triggered by `[Expand]`, `[Previous]`, or `[Next]` in chat, and does not clear items again |
| `/killitem config blacklist` | Shows the current item blacklist |
| `/killitem config blacklist add <item>` | Adds the specified item to the blacklist |
| `/killitem config blacklist remove <item>` | Removes the specified item from the blacklist |
| `/killitem config blacklist clear` | Clears the blacklist |
| `/killitem config clearNamedItems` | Shows whether named item entities will be cleared |
| `/killitem config clearNamedItems <true\|false>` | Sets whether named item entities will be cleared |

### Parameters

| Parameter | Description | Example |
| - | - | - |
| `<radius>` | Cleanup radius, only used by `/killitem range` | `64` |
| `<dimension>` | Dimension registry ID | `minecraft:overworld`, `minecraft:the_nether`, `minecraft:the_end` |
| `<resultId>` | Cleanup detail cache ID, provided automatically by the clickable cleanup result buttons | `a1b2c3...` |
| `<page>` | Cleanup detail page number; values below 1 use page 1, and values beyond the end use the last page | `1` |
| `<item>` | Item registry ID | `minecraft:diamond`, `minecraft:netherite_ingot` |
| `<true\|false>` | Boolean toggle | `true`, `false` |

### Behavior Notes

- Cleanup results are shown as a multi-line summary with entity count, item count, and up to 5 item detail groups. If there are more than 5 groups, player chat feedback shows `[Expand]`; clicking it runs `/killitem detail <resultId> <page>` to view cached paged details and does not rerun `/killitem all`, `/killitem dimension`, or `/killitem range`.
- Cleanup detail caches expire after about 10 minutes, after which the cleanup command must be run again. Console, command block, and RCON cleanup executions only show a plain truncated summary and do not provide clickable expansion.
- If configuration loading fails, defaults are used temporarily and further configuration writes are rejected to protect the existing blacklist and settings. Fix the configuration file, then restart the server or re-enter the world.

## /machineStatus

### Related Rule

`commandMachineStatus`
`machineStatusRollbackWarning`

### Command Syntax

| Command | Description |
| - | - |
| `/machineStatus add <dimension> <pos> <name>` | Adds a machine record and saves the current block state at the target position as the shutdown state |
| `/machineStatus remove <name>` | Removes the specified machine record |
| `/machineStatus rename <name> <newName>` | Renames the specified machine record |
| `/machineStatus update <name>` | Updates the saved shutdown state with the current block state at the recorded position |
| `/machineStatus move <name> <dimension> <pos>` | Moves the machine target to a new position and saves that block's current state as the new shutdown state |
| `/machineStatus list` | Lists all recorded machines with their current status |
| `/machineStatus list running` | Lists only machines whose current block state differs from the saved shutdown state while keeping the same block type |
| `/machineStatus list stopped` | Lists only machines whose current block state exactly matches the saved shutdown state |
| `/machineStatus list invalid` | Lists only machines with invalid status, such as missing dimensions, invalid saved states, or changed block types |
| `/machineStatus list unloaded` | Lists only machines whose target chunk is currently not loaded |
| `/machineStatus info <name>` | Shows detailed information for the specified machine |

### Parameters

| Parameter | Description | Example |
| - | - | - |
| `<dimension>` | Dimension registry ID | `minecraft:overworld`, `minecraft:the_nether`, `minecraft:the_end` |
| `<pos>` | Target block position | `100 64 -20` |
| `<name>` | Unique machine name. Names matching Brigadier's unquoted single-token rules can be entered directly, including `-`, `_`, `.`, and `+`; Chinese, spaces, or any other content that cannot be parsed as an unquoted single token must be wrapped in double quotes | `ironFarm`, `farm-1.2+test`, `"Piglin Trading Hall"`, `"Nether Portal Switch"` |

### Status Meanings

| Status | Description |
| - | - |
| `Invalid` | The dimension is missing, the saved block state cannot be parsed, the block type changed, or the current block can no longer be compared safely |
| `Running` | The target chunk is loaded, the current block state can be read, the block type is unchanged, and the current state differs from the saved shutdown state |
| `Stopped` | The target chunk is loaded and the current block state exactly matches the saved shutdown state |
| `Unloaded` | The dimension exists but the target chunk has not finished loading; the command neither force-loads chunks nor waits for loading chunks |

### Behavior Notes

- If machine configuration loading fails, empty records are used temporarily and further record changes are rejected to protect existing data. Fix the configuration file, then restart the server or re-enter the world.
- To receive real-time chat notifications when registered machine states change, subscribe to `/log machineStatus`; see the [Logger List](loggers_en.md#machinestatus).

## /netherPortalCreationController

### Related Rule

`commandNetherPortalCreationController`

### Command Syntax

| Command | Description |
| - | - |
| `/netherPortalCreationController mode vanilla` | Sets the mode to `vanilla` (vanilla behavior) |
| `/netherPortalCreationController mode whitelist` | Sets the mode to `whitelist` |
| `/netherPortalCreationController mode blacklist` | Sets the mode to `blacklist` |
| `/netherPortalCreationController whitelist [list]` | Shows the current whitelist entry count and entries (omitting `list` is equivalent to `/netherPortalCreationController whitelist list`) |
| `/netherPortalCreationController whitelist add <entity>` | Adds the specified entity type to the whitelist |
| `/netherPortalCreationController whitelist remove <entity>` | Removes the specified entity type from the whitelist |
| `/netherPortalCreationController whitelist clear` | Clears the whitelist |
| `/netherPortalCreationController blacklist [list]` | Shows the current blacklist entry count and entries (omitting `list` is equivalent to `/netherPortalCreationController blacklist list`) |
| `/netherPortalCreationController blacklist add <entity>` | Adds the specified entity type to the blacklist |
| `/netherPortalCreationController blacklist remove <entity>` | Removes the specified entity type from the blacklist |
| `/netherPortalCreationController blacklist clear` | Clears the blacklist |

### Parameters

| Parameter | Description | Example |
| - | - | - |
| `<entity>` | Entity type registry ID (the `minecraft:` prefix may be omitted; includes `minecraft:player`; `#tag` and entity selectors are not supported); `add` requires the ID to exist in the registry, while `remove` also allows removing valid identifiers already present in the current list | `minecraft:player`, `zombie`, `minecraft:item` |

### Behavior Notes

- Only controls creating a new portal in the target dimension when an entity passes through a nether portal. Teleportation to an existing exit portal and igniting obsidian frames in the same dimension are unaffected.
- `/netherPortalCreationController whitelist [list]` and `/netherPortalCreationController blacklist [list]` only output the entry count and entries of the queried list (joined with `, ` in stored order, or `none` when empty), without mixing in the current `mode` or write-protection status; omitting `list` is fully equivalent to including `list`.
- Defaults to `vanilla` mode with empty whitelist and blacklist: `vanilla` keeps vanilla behavior; `whitelist` allows only listed entity types to create portals (an empty whitelist blocks all entities); `blacklist` blocks listed entity types from creating portals (an empty blacklist allows all entities).
- Persists per world at `carpet-ice-addition/nether_portal_creation_controller.json` under the world directory (stored independently for each world), created upon the first command modification.
- If reading fails when loading a world due to malformed JSON or an invalid `mode` value, an error is logged, the controller falls back to `vanilla` with empty lists, and write protection is enabled to reject subsequent command writes until the file is fixed and the server is restarted or the world is re-entered.

## /weakload

### Related Rule

`commandWeakload`

### Command Syntax

| Command | Description |
| - | - |
| `/weakload add <from> [<to>]` | Marks the specified chunk (or chunk area) as weak loaded |
| `/weakload remove <from> [<to>]` | Removes weak loading for the specified chunk (or chunk area) |
| `/weakload remove all` | Removes all weak loaded chunks in the current dimension |
| `/weakload query [<pos>]` | Queries chunks marked as weak loaded by this command in the current dimension |

### Parameters

| Parameter | Description | Example |
| - | - | - |
| `<from>` | Starting block column coordinates (X and Z only); when `<to>` is omitted, only the containing chunk is affected | `100 -200` |
| `<to>` | Ending block column coordinates, forming a rectangular chunk area together with `<from>` | `200 -100` |
| `<pos>` | Block column coordinates to query; when omitted, all weak loaded chunks in the current dimension are listed | `0 0` |

### Behavior Notes

- The command syntax, coordinate interpretation, and area limits (at most 256 chunks per invocation, coordinates must be within -30000000 to 29999999) match vanilla `/forceload`; the command operates on the dimension of the command source.
- Stronger loading sources such as players and `/forceload` naturally provide a higher loading level following vanilla rules, and the chunk falls back to weak loading once the stronger source is gone.
- Weak load records are stored in `carpet-ice-addition/weakload.json` under the world directory and are restored automatically after a server restart or re-entering a singleplayer world; records of temporarily missing dimensions are kept and never deleted by changes to other dimensions.
- If the data file is corrupted, the original file is renamed to `weakload.json.corrupt` before continuing with empty records; if the rename fails, the data enters protection mode and rejects further changes until the world files are fixed and the server restarted.
