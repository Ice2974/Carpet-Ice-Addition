package mob_spawning;

import java.util.List;
import java.util.ArrayList;
import net.fabricmc.api.ModInitializer;
import net.fabricmc.fabric.api.command.v2.CommandRegistrationCallback;
import net.minecraft.commands.Commands;
import net.minecraft.network.chat.Component;
import net.minecraft.server.level.ServerLevel;
import net.minecraft.world.entity.EntitySpawnReason;
import net.minecraft.world.entity.EntityType;
import net.minecraft.world.entity.Mob;
import net.minecraft.world.item.Item;
import net.minecraft.world.item.Items;

public final class Spears implements ModInitializer {
    private record Sample(EntityType<? extends Mob> type, int seed, Item spear, Item sword) {}

    private final List<Sample> samples = new ArrayList<>();

    @Override
    public void onInitialize() {
        CommandRegistrationCallback.EVENT.register((dispatcher, access, env) -> {
            dispatcher.register(Commands.literal("spear_probe_camel_rider").executes(context -> {
                var source = context.getSource();
                var level = source.getLevel();
                for (int seed = 0; seed < 256; seed++) {
                    var mob = EntityType.HUSK.create(level, EntitySpawnReason.NATURAL);
                    try {
                        mob.setPos(source.getPosition());
                        mob.getRandom().setSeed(seed);
                        level.getRandom().setSeed(seed);
                        mob.finalizeSpawn(level, level.getCurrentDifficultyAt(mob.blockPosition()),
                                EntitySpawnReason.NATURAL, null);
                        if (mob.getVehicle() != null && mob.getVehicle().getType() == EntityType.CAMEL_HUSK) {
                            var result = seed + " " + mob.getMainHandItem().getItem().getDescriptionId();
                            source.sendSuccess(() -> Component.literal(result), false);
                            return 1;
                        }
                    } finally {
                        mob.getRootVehicle().getSelfAndPassengers().toList().forEach(entity -> entity.discard());
                    }
                }
                return 0;
            }));
            dispatcher.register(Commands.literal("spear_probe_horse_rider").executes(context -> {
                var source = context.getSource();
                var level = source.getLevel();
                var horse = EntityType.ZOMBIE_HORSE.create(level, EntitySpawnReason.NATURAL);
                try {
                    horse.setPos(source.getPosition());
                    horse.getRandom().setSeed(0L);
                    level.getRandom().setSeed(0L);
                    horse.finalizeSpawn(level, level.getCurrentDifficultyAt(horse.blockPosition()),
                            EntitySpawnReason.NATURAL, null);
                    if (horse.getFirstPassenger() instanceof Mob rider) {
                        var result = rider.getMainHandItem().getItem().getDescriptionId();
                        source.sendSuccess(() -> Component.literal(result), false);
                        return 1;
                    }
                    return 0;
                } finally {
                    horse.getRootVehicle().getSelfAndPassengers().toList().forEach(entity -> entity.discard());
                }
            }));
            for (var reason : List.of(EntitySpawnReason.NATURAL, EntitySpawnReason.CHUNK_GENERATION,
                    EntitySpawnReason.STRUCTURE, EntitySpawnReason.COMMAND)) {
                dispatcher.register(Commands.literal("spear_probe_" + reason.name()).executes(context -> {
                    var source = context.getSource();
                    var level = source.getLevel();
                    if (samples.isEmpty()) {
                        for (var type : List.of(EntityType.ZOMBIE, EntityType.ZOMBIE_VILLAGER, EntityType.HUSK,
                                EntityType.ZOMBIFIED_PIGLIN, EntityType.PIGLIN)) {
                            boolean gold = type == EntityType.ZOMBIFIED_PIGLIN || type == EntityType.PIGLIN;
                            var spear = gold ? Items.GOLDEN_SPEAR : Items.IRON_SPEAR;
                            for (int seed = 0; seed < 2048; seed++) {
                                if (hand(level, source.getPosition(), type, EntitySpawnReason.COMMAND, seed) == spear) {
                                    samples.add(new Sample(type, seed, spear, gold ? Items.GOLDEN_SWORD : Items.IRON_SWORD));
                                    break;
                                }
                            }
                        }
                    }
                    var result = new StringBuilder();
                    for (var sample : samples) {
                        var item = hand(level, source.getPosition(), sample.type(), reason, sample.seed());
                        result.append(item == sample.spear() ? "P" : item == sample.sword() ? "S" : "?");
                    }
                    source.sendSuccess(() -> Component.literal(result.toString()), false);
                    return 1;
                }));
            }
        });
    }

    // 走实际装备初始化，复用关闭规则时确实出矛的种子。
    private static Item hand(ServerLevel level, net.minecraft.world.phys.Vec3 pos,
                             EntityType<? extends Mob> type, EntitySpawnReason reason, int seed) {
        var mob = type.create(level, reason);
        try {
            // 实心区域排除额外的骑乘生成，开阔地骑手另测。
            mob.setPos(pos);
            if (reason == EntitySpawnReason.STRUCTURE && type == EntityType.PIGLIN) {
                // 结构猪灵跳过随机武器分配，模拟模板携带的金矛。
                mob.setItemSlot(net.minecraft.world.entity.EquipmentSlot.MAINHAND, Items.GOLDEN_SPEAR.getDefaultInstance());
            }
            mob.getRandom().setSeed(seed);
            level.getRandom().setSeed(seed);
            mob.finalizeSpawn(level, level.getCurrentDifficultyAt(mob.blockPosition()), reason, null);
            return mob.getMainHandItem().getItem();
        } finally {
            mob.getRootVehicle().getSelfAndPassengers().toList().forEach(entity -> entity.discard());
        }
    }
}
