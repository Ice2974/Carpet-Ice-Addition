package com.ice2974.carpeticeaddition.rules;

import com.ice2974.carpeticeaddition.settings.CarpetIceAdditionSettings;
import net.minecraft.server.level.ServerLevel;
import net.minecraft.world.damagesource.DamageSource;
import net.minecraft.world.damagesource.DamageTypes;
import net.minecraft.world.entity.LivingEntity;
import net.minecraft.world.entity.monster.warden.Warden;
import net.minecraft.world.entity.player.Player;
import net.minecraft.world.item.Items;

/**
 * {@code sonicBoomDropsEchoShards} 规则的判定与掉落辅助逻辑。
 *
 * <p>在 {@link LivingEntity#dropAllDeathLoot(ServerLevel, DamageSource)} 的原版掉落条件分支内调用，
 * 自动遵循原版 {@code shouldDropLoot} 与 {@code doMobLoot}（{@code MOB_DROPS}）语义，
 * 并通过原版死亡防重入流程避免重复掉落。
 */
public final class SonicBoomDropsEchoShardsHelper {
    private SonicBoomDropsEchoShardsHelper() {
    }

    /**
     * 纯条件判定：校验规则开关、非玩家实体、音波伤害类型及坚守者直接攻击身份。
     */
    public static boolean shouldDropEchoShard(
            boolean ruleEnabled,
            boolean victimIsPlayer,
            boolean isSonicBoomDamage,
            boolean attackerIsWarden,
            boolean directAttackerIsWarden
    ) {
        return ruleEnabled
                && !victimIsPlayer
                && isSonicBoomDamage
                && attackerIsWarden
                && directAttackerIsWarden;
    }

    /**
     * 运行期判定：当规则开启且非玩家生物被坚守者的音波攻击直接杀死时返回 {@code true}。
     */
    public static boolean shouldDropEchoShard(LivingEntity victim, DamageSource source) {
        if (!CarpetIceAdditionSettings.sonicBoomDropsEchoShards || victim == null || source == null) {
            return false;
        }
        return shouldDropEchoShard(
                true,
                victim instanceof Player,
                source.is(DamageTypes.SONIC_BOOM),
                source.getEntity() instanceof Warden,
                source.getDirectEntity() instanceof Warden
        );
    }

    /**
     * 满足条件时使用原版物品掉落方法在死亡生物位置额外生成 1 个回响碎片（不受抢夺影响）。
     */
    public static void tryDropEchoShard(LivingEntity victim, ServerLevel level, DamageSource source) {
        if (level == null || !shouldDropEchoShard(victim, source)) {
            return;
        }
//#if MC>=12103
        victim.spawnAtLocation(level, Items.ECHO_SHARD);
//#else
//$$        victim.spawnAtLocation(Items.ECHO_SHARD);
//#endif
    }
}
