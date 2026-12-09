package com.ice2974.carpeticeaddition.villagerevents;

import carpet.CarpetSettings;
import com.ice2974.carpeticeaddition.translation.TranslationFormatUtil;
//#if MC>=12105
import net.minecraft.core.Holder;
//#else
//$$ import net.minecraft.core.registries.BuiltInRegistries;
//#endif
import net.minecraft.locale.Language;
import net.minecraft.network.chat.Component;
import net.minecraft.resources.Identifier;
import net.minecraft.world.entity.npc.villager.Villager;
import net.minecraft.world.entity.npc.villager.VillagerProfession;

final class VillagerIdentity {
    private VillagerIdentity() { }
    static Component create(Villager villager) {
//#if MC>=260000
//$$        if (villager.isBaby()) {
//$$            return named(villager, babyName());
//$$        }
//#endif
//#if MC>=12105
        Holder<VillagerProfession> profession = villager.getVillagerData().profession();
        Identifier id = profession.unwrapKey().map(key -> key.identifier()).orElse(null);
        String identifier = id == null ? null : id.toString();
        boolean nitwit = "minecraft:nitwit".equals(identifier);
        boolean unemployed = "minecraft:none".equals(identifier);
//#else
//$$        VillagerProfession profession = villager.getVillagerData().getProfession();
//$$        ResourceLocation id = BuiltInRegistries.VILLAGER_PROFESSION.getKey(profession);
//$$        boolean nitwit = profession == VillagerProfession.NITWIT;
//$$        boolean unemployed = profession == VillagerProfession.NONE;
//#endif
        Component identity =
//#if MC<260000
                villager.isBaby() ? babyName() :
//#endif
                nitwit ? Component.literal(TranslationFormatUtil.translate("logger.carpet-ice-addition.villager_events.nitwit"))
                : unemployed ? Component.literal(TranslationFormatUtil.translate("logger.carpet-ice-addition.villager_events.unemployed"))
                : professionName(id);
        return named(villager, identity);
    }

    private static Component babyName() {
        return Component.literal(TranslationFormatUtil.translate("logger.carpet-ice-addition.villager_events.baby"));
    }

    private static Component named(Villager villager, Component identity) {
        if (!villager.hasCustomName()) return identity;
        boolean chinese = CarpetSettings.language != null && CarpetSettings.language.toLowerCase(java.util.Locale.ROOT).startsWith("zh");
        return named(villager.getCustomName().copy(), identity, chinese);
    }
    private static Component professionName(Identifier id) {
//#if MC>=12105
        if (id == null) { VillagerEventsCompatibility.report("identity", new IllegalStateException("Villager profession has no registry key")); return Component.literal(TranslationFormatUtil.translate("logger.carpet-ice-addition.villager_events.unknown_profession")); }
//#else
//$$         if (id == null) { VillagerEventsCompatibility.report("identity", new IllegalStateException("Villager profession has no registry id")); return Component.literal(TranslationFormatUtil.translate("logger.carpet-ice-addition.villager_events.unknown_profession")); }
//#endif
        if ("minecraft".equals(id.getNamespace())) {
            String key = "entity.minecraft.villager." + id.getPath();
            return Component.translatableWithFallback(key, Language.getInstance().getOrDefault(key, id.toString()));
        }
        return Component.literal(id.toString());
    }
    private static Component named(Component name, Component value, boolean chinese) {
        return chinese ? Component.literal("“").append(name).append("”（").append(value).append("）") : Component.literal("\"").append(name).append("\" (").append(value).append(")");
    }
}
