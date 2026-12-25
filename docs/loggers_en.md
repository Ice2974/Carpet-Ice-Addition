# Logger List

## machineStatus

Monitors all machines registered via `/machineStatus` and notifies subscribed players in chat when an actual world block change causes a transition between different logical states among `Running`, `Stopped`, and `Invalid`.

- **Subscribe & Unsubscribe**: Use `/log machineStatus` to toggle subscription, or `/log machineStatus clear` / `/log clear` to unsubscribe. It can also be configured in Carpet's `defaultLoggers` rule. No sub-options are provided, per-machine subscription is not supported, and passing extra options is rejected.
- **Permissions**: Follows Carpet's native `/log` command permissions and is not restricted by the `commandMachineStatus` rule.
- **Scope & Trigger Conditions**: Monitors all registered machines and notifies only when an actual world block change transitions a machine between `Running`, `Stopped`, and `Invalid` (6 valid transitions in total). Status names keep the same colors as `/machineStatus`.
- **Silent Conditions** (no notification is sent):
  - Any transition involving `Unloaded` (including chunk loading and unloading);
  - Block state changes that do not change the machine's logical status;
  - Server startup and initial subscription;
  - Record management commands (`/machineStatus add`, `remove`, `rename`, `move`, `update`), even when `move` or `update` changes the machine's logical status.
- **Command & Notification Examples**:
  - Subscribe / unsubscribe: `/log machineStatus`, `/log machineStatus clear`
  - Message format: `[Machine Status] <machineName>: <oldStatus> → <newStatus>`
  - Message examples: `[Machine Status] ironFarm: Stopped → Running`, `[Machine Status] ironFarm: Running → Invalid`
- **Known Limitations & Recommendations**:
  - Rapid toggling, high-frequency redstone changes, or multiple machines switching together can generate frequent notifications;
  - Temporary intermediate block states during piston movement or retraction (such as `moving_piston`) will briefly trigger `Invalid` status notifications;
  - This logger does not apply debouncing, cooldowns, rate limiting, cross-event merging, or block-specific filtering. Prefer blocks that stably reflect machine state, such as redstone lamps or levers, as detection targets.

## villagerEvents

Logs actual villager deaths, successful zombie-villager conversions, and successful lightning-to-witch conversions. The default option is `all`.

| Option | Events |
| - | - |
| `all` | Death, zombification, and witch conversion. |
| `death` | Actual deaths only. |
| `zombified` | Actual zombie-villager conversions only. |
| `witch` | Actual lightning-to-witch conversions only. |

- `/log villagerEvents` is equivalent to `/log villagerEvents all`.
- Messages use `[VillagerEvents] <event> | <dimension> | X, Y, Z`.
- Baby, nitwit, unemployed adult, and employed adult villagers are distinguished, named villagers use `"Name" (Identity)`.
