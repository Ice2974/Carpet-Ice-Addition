# Command List

All three permission rules default to `ops`. Angle brackets mark required arguments, square brackets mark optional ones, and `|` separates alternatives.

## /killitem

`commandKillItem` controls access. Blacklisted items are exempt from cleanup.

| Command | Action |
| --- | --- |
| `/killitem range <radius>` | Clear drops within the given radius of the player in the current dimension, e.g. `/killitem range 64` |
| `/killitem dimension <dimension>` | Clear drops in one dimension, e.g. `minecraft:the_nether` |
| `/killitem all` | Clear drops in all loaded dimensions |
| `/killitem detail <resultId> <page>` | View cached details. Out-of-range pages resolve to the first or last page |
| `/killitem config blacklist` | Show the blacklist |
| `/killitem config blacklist <add\|remove> <item>` | Add or remove an item, e.g. `minecraft:diamond` |
| `/killitem config blacklist clear` | Empty the blacklist |
| `/killitem config clearNamedItems [true\|false]` | Show or set whether cleanup includes named drops |

The summary shows entity and item counts and up to five item types. For longer lists, players can expand the summary in chat. Page buttons supply the result ID and read cached details for about 10 minutes without repeating cleanup. The console, command blocks and RCON receive only the summary.

## /machineStatus

`commandMachineStatus` controls access. See also `machineStatusRollbackWarning` and [status notifications](loggers_en.md#machinestatus).

**Stop the machine before using `add`, `move` or `update`.** Each saves the target block’s current state as the stopped baseline. Use unique names and double-quote names containing spaces or Chinese characters.

```text
/machineStatus add minecraft:overworld 100 64 -20 "Iron Farm"
```

| Command | Action |
| --- | --- |
| `/machineStatus add <dimension> <pos> <name>` | Register a machine |
| `/machineStatus move <name> <dimension> <pos>` | Change the monitored position |
| `/machineStatus update <name>` | Refresh the stopped baseline |
| `/machineStatus rename <name> <newName>` | Rename a machine |
| `/machineStatus remove <name>` | Delete a record |
| `/machineStatus info <name>` | Show details |
| `/machineStatus list [status]` | List all machines or filter by one of the values below |

| Filter | Status | Meaning |
| --- | --- | --- |
| `running` | Running | Same block type, different state |
| `stopped` | Stopped | Exact match with the baseline |
| `invalid` | Invalid | Missing dimension, invalid baseline, changed block type or unsafe comparison |
| `unloaded` | Unloaded | The chunk is not ready. The command neither loads it nor waits for it |

## /netherPortalCreationController

`commandNetherPortalCreationController` controls access. Modes affect only new Nether portals created at the destination during travel. Existing portals and manually lit frames work as usual.

| Command | Action |
| --- | --- |
| `/netherPortalCreationController mode vanilla` | Restore vanilla behavior (default) |
| `/netherPortalCreationController mode whitelist` | Allow only listed entities. An empty list blocks everyone |
| `/netherPortalCreationController mode blacklist` | Block listed entities. An empty list allows everyone |
| `/netherPortalCreationController <listName> [list]` | Show the entry count and contents |
| `/netherPortalCreationController <listName> <add\|remove> <entity>` | Add or remove an entity type |
| `/netherPortalCreationController <listName> clear` | Empty the selected list |

Use `whitelist` or `blacklist` for `<listName>`. Both start empty. Supply an entity type ID such as `minecraft:player` or `zombie`. Tags and selectors are unsupported. Only registered types can be added. Valid IDs already listed can be removed even if the type is no longer registered.

The first change creates `carpet-ice-addition/nether_portal_creation_controller.json` in the world directory.

## Configuration read failures

The affected command blocks writes. Cleanup falls back to defaults, machine records appear empty, and portal control uses `vanilla` with empty lists. Repair the affected file, then restart the server or reopen the world.
