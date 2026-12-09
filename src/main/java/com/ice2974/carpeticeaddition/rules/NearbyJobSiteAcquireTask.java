package com.ice2974.carpeticeaddition.rules;

import com.google.common.collect.ImmutableMap;
import com.mojang.datafixers.util.Pair;
import java.util.function.Predicate;
import net.minecraft.core.GlobalPos;
import net.minecraft.core.Holder;
import net.minecraft.server.level.ServerLevel;
import net.minecraft.world.entity.ai.behavior.Behavior;
import net.minecraft.world.entity.ai.memory.MemoryModuleType;
import net.minecraft.world.entity.ai.village.poi.PoiManager;
import net.minecraft.world.entity.ai.village.poi.PoiType;
import net.minecraft.world.entity.npc.villager.Villager;
import net.minecraft.world.entity.npc.villager.VillagerProfession;
import net.minecraft.world.phys.Vec3;

/**
 * 近距离工作站认领与 POTENTIAL_JOB_SITE 清理任务。
 * villagerTradingOptimization 的无寻路职业链入口，不以 POTENTIAL_JOB_SITE 缺失作为任务级门控：
 * - POTENTIAL_JOB_SITE 缺失且 JOB_SITE 缺失（村民失站或失业）时，按原版 FindPointOfInterestTask 的
 *   20~40 tick 随机周期，在补货判定距离（调用与 VillagerWorkTask 相同的 BlockPos.isWithinDistance(Vec3d, double)，
 *   约 1.73 格）内搜索有空闲票据的工作站，经 PointOfInterestStorage.getPosition（含占票）确认后写入
 *   POTENTIAL_JOB_SITE，交由原版 UpdateJobSiteTask 完成 POTENTIAL_JOB_SITE → JOB_SITE 转换与职业赋值；
 *   职业谓词沿用原版 acquirableWorkstation：失业村民匹配全部可获取工作站，就业村民只匹配本职业工作站，
 *   傻瓜村民（NITWIT）谓词恒不匹配；
 * - POTENTIAL_JOB_SITE 存在但已超出原版转换距离（2.0 格）或跨维度时（村民被水流、活塞、载具等移离），
 *   先经原版 releaseTicketFor 释放票据，再清除记忆，避免票据与 POTENTIAL_JOB_SITE 永久卡住
 *   （原版依赖已被本规则删除的 WalkTowardsJobSiteTask 超时释放）。
 * JOB_SITE 按同一随机周期校验，不受原版 ValidateNearbyPoi 的 16 格范围限制；
 * 跨维度或已不匹配职业的绑定先释放票据再清除记忆，随后允许近距离重新认领，仍有效的远处绑定保留。
 * 节流状态仅保存在任务实例字段中，随 Brain 重建重置，不写 NBT 或其他持久化数据。
 * 实体位置访问器在 1.21.9 起由 getPos 改名 getEntityPos，本档位统一用 getX/getY/getZ 构造等值 Vec3d 共编译。
 */
public class NearbyJobSiteAcquireTask extends Behavior<Villager> {
    /**
     * 与 VillagerWorkTask.MAX_DISTANCE（私有常量，值 1.73）同一数值与距离方法，
     * 保证能认领的工作站必在补货判定距离内。
     */
    private static final double WORK_DISTANCE = 1.73D;
    /** 与原版 UpdateJobSiteTask 的 POTENTIAL_JOB_SITE → JOB_SITE 转换距离阈值一致。 */
    private static final double CONVERSION_DISTANCE = 2.0D;
    /** 与原版 FindPointOfInterestTask 相同的 20~40 tick 随机重试周期。 */
    private static final long RETRY_INTERVAL = 20L;
    private static final int RETRY_INTERVAL_JITTER = 20;

    private final Predicate<Holder<PoiType>> workstationPredicate;
    private final Predicate<Holder<PoiType>> heldWorkstationPredicate;
    private long nextCheckTime;

//#if MC>=12105
    public NearbyJobSiteAcquireTask(Holder<VillagerProfession> profession) {
        super(ImmutableMap.of());
        this.workstationPredicate = profession.value().acquirableJobSite();
        this.heldWorkstationPredicate = profession.value().heldJobSite();
    }
//#else
//$$     public NearbyJobSiteAcquireTask(VillagerProfession profession) {
//$$         super(ImmutableMap.of());
//$$         this.workstationPredicate = profession.acquirableJobSite();
//$$         this.heldWorkstationPredicate = profession.heldJobSite();
//$$     }
//#endif

    @Override
    protected boolean checkExtraStartConditions(ServerLevel world, Villager entity) {
        if (entity.getBrain().hasMemoryValue(MemoryModuleType.POTENTIAL_JOB_SITE)) {
            this.cleanUpDisplacedPotentialSite(world, entity);
            return false;
        }
        if (entity.isBaby()) {
            return false;
        }
        if (this.nextCheckTime == 0L) {
            this.nextCheckTime = world.getGameTime() + world.getRandom().nextInt(RETRY_INTERVAL_JITTER);
            return false;
        }
        return world.getGameTime() >= this.nextCheckTime;
    }

    @Override
    protected void start(ServerLevel world, Villager entity, long time) {
        this.nextCheckTime = time + RETRY_INTERVAL + world.getRandom().nextInt(RETRY_INTERVAL_JITTER);
        this.cleanUpInvalidJobSite(world, entity);
        if (entity.getBrain().hasMemoryValue(MemoryModuleType.JOB_SITE)) {
            return;
        }
        Vec3 entityPos = villagerPosition(entity);
        PoiManager poiStorage = world.getPoiManager();
        poiStorage.findAllClosestFirstWithType(
                        this.workstationPredicate, pos -> true, entity.blockPosition(), 2, PoiManager.Occupancy.HAS_SPACE)
                .map(Pair::getSecond)
                .filter(pos -> pos.closerToCenterThan(entityPos, WORK_DISTANCE))
                .filter(pos -> poiStorage.take(this.workstationPredicate, (entry, blockPos) -> blockPos.equals(pos), pos, 1).isPresent())
                .findFirst()
                .ifPresent(pos -> entity.getBrain()
                        .setMemory(MemoryModuleType.POTENTIAL_JOB_SITE, GlobalPos.of(world.dimension(), pos)));
    }

    private void cleanUpInvalidJobSite(ServerLevel world, Villager entity) {
        entity.getBrain()
                .getMemory(MemoryModuleType.JOB_SITE)
                .filter(pos -> pos.dimension() != world.dimension()
                        || !world.getPoiManager().exists(pos.pos(), this.heldWorkstationPredicate))
                .ifPresent(pos -> {
                    // releasePoi 需要读取尚未清除的 GlobalPos，并在原绑定维度释放票据。
                    entity.releasePoi(MemoryModuleType.JOB_SITE);
                    entity.getBrain().eraseMemory(MemoryModuleType.JOB_SITE);
                });
    }

    private static Vec3 villagerPosition(Villager entity) {
//#if MC>=12105 && MC<260000
        return new Vec3(entity.getX(), entity.getY(), entity.getZ());
//#else
//$$        return entity.position();
//#endif
    }

    private void cleanUpDisplacedPotentialSite(ServerLevel world, Villager entity) {
        Vec3 entityPos = villagerPosition(entity);
        entity.getBrain()
                .getMemory(MemoryModuleType.POTENTIAL_JOB_SITE)
                .filter(pos -> pos.dimension() != world.dimension()
//#if MC<260300
                        || (!pos.pos().closerToCenterThan(entityPos, CONVERSION_DISTANCE) && !entity.assignProfessionWhenSpawned()))
//#else
//$$                         || !pos.pos().closerToCenterThan(entityPos, CONVERSION_DISTANCE))
//#endif
                .ifPresent(pos -> {
                    entity.releasePoi(MemoryModuleType.POTENTIAL_JOB_SITE);
                    entity.getBrain().eraseMemory(MemoryModuleType.POTENTIAL_JOB_SITE);
                });
    }
}
