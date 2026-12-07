# Third-Party Notices

This file records the third-party build tooling and architecture provenance used by Carpet Ice Addition, and acknowledges the projects that inspired its feature designs.

The license of Carpet Ice Addition's own code is described in [LICENSE](LICENSE). Licenses mentioned in this file belong to the respective third-party projects; they do not change the licensing of Carpet Ice Addition's own code.

## Build Tooling and Architecture Provenance

### liuyuexiaoyu1/preprocessor

- Related build-time dependency: multi-version source preprocessing
- Upstream project liuyuexiaoyu1/preprocessor, a fork of Fallen-Breath/preprocessor (itself a fork of ReplayMod/preprocessor), https://github.com/liuyuexiaoyu1/preprocessor
- Consumed via JitPack (`com.github.liuyuexiaoyu1:preprocessor`, pinned to full commit `3c9230a9a0bec52b74dc6c10d03b7ad09b22498c`, branch `dev`) as a Gradle build plugin
- Original project license: GPL-3.0-or-later
- Notes Build-time only Gradle plugin that preprocesses the root source tree per Minecraft version (`//#if MC` macros, version graph with mapping edges, unobfuscated 26.x support). It is not compiled into, linked with, or distributed in any release artifact. Its license belongs to the tool itself and does not relicense Carpet Ice Addition's own code. The plugin transitively consumes `com.github.liuyuexiaoyu1:remap` (JitPack ref `1d797e8`, short commit hash chosen upstream) plus `net.fabricmc:mapping-io` and `org.ow2.asm:asm` at build time; these are likewise build-time only.

### Fallen-Breath/fabric-mod-template

- Related architecture provenance: multi-version preprocess build architecture
- Upstream project Fallen-Breath/fabric-mod-template, https://github.com/Fallen-Breath/fabric-mod-template
- Original project license: LGPL-3.0 (applies to the template itself)
- Notes The multi-version source architecture used by this project (root source tree + per-version overrides + preprocess version graph) is modeled after the architecture family introduced by fabric-mod-template, which is also the base of Carpet TIS Addition and Carpet AMS Addition. The current build implementation (settings.json-driven platform registry, unified per-version data-driven common build script with dynamic Loom plugin application, mixin config generation, resource collision invariants) was constructed for Carpet Ice Addition's own platform structure with substantial modifications, and no template files are shipped in this repository. The template's license does not apply to Carpet Ice Addition's source code or release artifacts.

## Inspirations and Acknowledgements

The following projects inspired feature designs, rule behaviors, or architecture ideas in Carpet Ice Addition. The corresponding implementations were written independently for Carpet Ice Addition and do not incorporate source code from those projects. Upstream licenses are recorded as information about those projects, not as the license of Carpet Ice Addition's implementations.

### Fabric Carpet

- Related rule `drownedSpawningInOceanRuins`
- Upstream project Fabric Carpet, https://github.com/gnembon/fabric-carpet
- Original project license: MIT (Copyright (c) 2020 gnembon)
- Notes The behavior design refers to Fabric Carpet's `shulkerSpawningInEndCities`. Carpet Ice Addition registers its own cold and warm ocean ruin entries by calling Fabric Carpet's public `SpawnOverrides.addOverride` method; no Fabric Carpet implementation source code was copied. This method is not a guaranteed stable Carpet Extension API.

### Carpet-Fixes

- Related rule `recordWorldEventFix`
- Upstream project Carpet-Fixes, https://github.com/FxMorin/carpet-fixes
- Original project license: MIT (Copyright (c) 2020 Fx Morin)
- Notes The rule targets the same Minecraft bug. The feature design was inspired by Carpet-Fixes; the Carpet Ice Addition implementation was written independently and uses its own event timing logic.

### Carpet-TCTC-Addition

- Related rules `botTabListNamePrefix`, `botTabListNameSuffix`, `disableIllegalTextCharacterCheck`
- Upstream project Carpet-TCTC-Addition, https://github.com/The-Cat-Town-Craft/Carpet-TCTC-Addition
- Original project license: LGPL-3.0
- Notes The feature behaviors, including the shared-character-check interception approach of `disableIllegalTextCharacterCheck`, were inspired by the original project. The Carpet Ice Addition implementations were written independently for its architecture and supported versions.

### DoormatCarpetExtension

- Related rule `disablePlayerAttackingTamedMobs`
- Upstream project DoormatCarpetExtension, https://github.com/axialeaa/DoormatCarpetExtension
- Original project license: LGPL-3.0
- Notes The rule behavior was inspired by the original project. The Carpet Ice Addition implementation was written independently and adjusted for Carpet Ice Addition.

### carpet-redcraft-addons

- Related rules `itemFrameInvisible`, `itemFrameFixed`
- Upstream project carpet-redcraft-addons, https://github.com/MultiCoreNetwork/carpet-redcraft-addons
- Related original rule `betterItemFrames`
- Original project license: AGPL-3.0
- Notes The feature design was inspired by the `betterItemFrames` rule (a scarpet-script based implementation) of carpet-redcraft-addons. The Carpet Ice Addition implementation was written independently as a Java mixin-based implementation for its target versions and layering structure, and does not incorporate source code from that project.

### Carpet Sky Additions

- Related rule `renewableRawIron`
- Upstream project CarpetSkyAdditions-Reborn, https://github.com/TreeOfSelf/CarpetSkyAdditions-Reborn (a continuation of Carpet Sky Additions, https://github.com/jsorrell/CarpetSkyAdditions)
- Original project license: MIT (Copyright (c) 2021-2023 Jack Sorrell)
- Notes The trade-injection approach (appending a custom `MerchantOffer` after vanilla trade generation) was referenced from the `tallFlowersFromWanderingTrader` rule (`WanderingTraderHelper` / `WanderingTraderMixin`) of that project. The Carpet Ice Addition implementation was written independently: `renewableRawIron` targets villagers (Mason) instead of the wandering trader, uses different trade parameters, adds a base-cost idempotence check, and covers a different generation path and version range. No source code was copied from that project.

### Carpet TIS Addition

- Related architecture inspiration: multi-version preprocess source architecture
- Upstream project Carpet TIS Addition, https://github.com/TISUnion/Carpet-TIS-Addition
- Original project license: LGPL-3.0
- Notes The multi-version source architecture of this project is modeled after Carpet TIS Addition. The Carpet Ice Addition build implementation was written independently for its own platform structure.

### Carpet AMS Addition

- Related architecture reference: multi-version preprocess source architecture
- Upstream project Carpet AMS Addition, https://github.com/Minecraft-AMS/Carpet-AMS-Addition
- Original project license: LGPL-3.0
- Notes Carpet AMS Addition, which follows the same architecture family, served as a concrete reference when planning the migration to the multi-version preprocess source architecture. The Carpet Ice Addition build implementation was written independently for its own platform structure.
