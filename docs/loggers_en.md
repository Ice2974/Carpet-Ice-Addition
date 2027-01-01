# Logger List

Use `/log <logger>` to toggle a subscription, `/log <logger> clear` to unsubscribe from one logger, or `/log clear` to unsubscribe from all. Carpet’s `/log` permissions apply. Set default subscriptions with `defaultLoggers`.

## machineStatus

`/log machineStatus` monitors [all registered machines](commands_en.md#machinestatus). It takes no options and works independently of `commandMachineStatus`.

Chat alerts appear only when a block change in the world switches a machine between Running, Stopped and Invalid. For example, `[Machine Status] ironFarm: Stopped → Running`.

Startup, initial subscription, record edits, chunk loading or unloading, and block changes that leave the machine status unchanged produce no alerts.

Alerts have no rate limit or grouping. Fast redstone can flood chat, and `moving_piston` can briefly trigger Invalid during piston movement. Monitor a stable indicator such as a redstone lamp or lever.

## villagerEvents

`/log villagerEvents [option]` reports villager events. The default option is `all`.

| Option | Event |
| --- | --- |
| `all` | All events below |
| `death` | Death, excluding conversions |
| `zombified` | Successful conversion to a zombie villager |
| `witch` | Successful conversion to a witch after a lightning strike |

Messages follow `[VillagerEvents] <event> | <dimension> | X, Y, Z`. They distinguish babies, nitwits, unemployed adults and employed adults. Named villagers appear as `"Name" (Identity)`.
