package com.ice2974.carpeticeaddition.rules;

import com.ice2974.carpeticeaddition.settings.CarpetIceAdditionSettings;
import net.minecraft.server.level.ServerLevel;
import net.minecraft.util.RandomSource;
import net.minecraft.world.entity.LivingEntity;
import net.minecraft.world.entity.animal.golem.IronGolem;
import net.minecraft.world.item.ItemStack;
import net.minecraft.world.item.Items;

/**
 * {@code ironGolemDropsRawIron} 规则的判定与掉落辅助逻辑。
 *
 * <p>在 {@link LivingEntity#dropAllDeathLoot(ServerLevel, net.minecraft.world.damagesource.DamageSource)}
 * 的原版掉落条件分支内（{@code dropCustomDeathLoot} 调用点前）触发，保留原版铁锭与虞美人掉落，
 * 并自动遵循原版 {@code shouldDropLoot}、{@code doMobLoot}（{@code MOB_DROPS}）及死亡防重入语义；
 * 不区分铁傀儡是否由玩家建造，也不限制死亡来源，掉落数量不受抢夺附魔影响。
 */
public final class IronGolemDropsRawIronHelper {

    /** 每次死亡额外掉落粗铁数量下限（含）。 */
    static final int RAW_IRON_MIN = 3;

    /** 每次死亡额外掉落粗铁数量上限（含）。 */
    static final int RAW_IRON_MAX = 5;

    /** 区间宽度（3/4/5 共 3 种取值）。 */
    private static final int RAW_IRON_SPAN = RAW_IRON_MAX - RAW_IRON_MIN + 1;

    private IronGolemDropsRawIronHelper() {
    }

    /**
     * 纯逻辑判定：校验规则开关与目标实体是否为铁傀儡。
     */
    public static boolean shouldDropRawIron(boolean ruleEnabled, boolean isIronGolem) {
        return ruleEnabled && isIronGolem;
    }

    /**
     * 运行期判定：当规则开启且目标实体为 {@link IronGolem} 时返回 {@code true}。
     */
    public static boolean shouldDropRawIron(LivingEntity entity) {
        if (!CarpetIceAdditionSettings.ironGolemDropsRawIron || entity == null) {
            return false;
        }
        return shouldDropRawIron(true, entity instanceof IronGolem);
    }

    /**
     * 掷出一次额外掉落的粗铁数量（闭区间 3～5）。
     */
    public static int rollRawIronCount(RandomSource random) {
        if (random == null) {
            throw new IllegalArgumentException("random must not be null");
        }
        return RAW_IRON_MIN + random.nextInt(RAW_IRON_SPAN);
    }

    /**
     * 满足条件时在铁傀儡死亡位置额外掉落 1 组 3～5 个粗铁（不受抢夺影响）。
     */
    public static void tryDropRawIron(LivingEntity entity, ServerLevel level) {
        if (!CarpetIceAdditionSettings.ironGolemDropsRawIron || level == null || !(entity instanceof IronGolem ironGolem)) {
            return;
        }
        int count = rollRawIronCount(ironGolem.getRandom());
        ItemStack stack = new ItemStack(Items.RAW_IRON, count);
//#if MC>=12103
        ironGolem.spawnAtLocation(level, stack);
//#else
//$$        ironGolem.spawnAtLocation(stack);
//#endif
    }
}
