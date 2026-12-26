package com.ice2974.carpeticeaddition.command;

import com.ice2974.carpeticeaddition.command.MachineStatusPositionIndex.IndexedMachine;
import com.ice2974.carpeticeaddition.command.MachineStatusStateUtil.ParsedState;
import net.minecraft.core.BlockPos;
import net.minecraft.resources.ResourceKey;
import net.minecraft.server.level.ServerLevel;
import net.minecraft.world.level.Level;
import net.minecraft.world.level.block.state.BlockState;
import net.minecraft.world.level.chunk.LevelChunk;

import java.util.ArrayList;
import java.util.List;

/**
 * 基于 {@code Level.setBlock} 的事件驱动机器状态监控协调器。
 *
 * <p>事件语义：对同一 {@code (dimension, posLong)}，比较最外层同步 {@code Level.setBlock}
 * 调用前的真实方块状态与该最外层调用正常结束时的最终方块状态。同步嵌套回弹（A→B→A）静默，
 * 同步嵌套级联（A→B→C）仅按 A→C 判定。不同坐标间的级联按同步递归完成顺序各自独立评估，
 * 不保证跨坐标的全局顺序。</p>
 */
public final class MachineStatusMonitor {
    @FunctionalInterface
    interface NotificationSink {
        void accept(String machineName, MachineStatusKind oldKind, MachineStatusKind newKind);
    }

    private static volatile MachineStatusPositionIndex index = MachineStatusPositionIndex.EMPTY;
    private static volatile NotificationSink notificationSink = MachineStatusLogger::notifyTransition;
    private static final ThreadLocal<ArrayList<ActivePosition>> ACTIVE_POSITIONS = new ThreadLocal<>();

    private MachineStatusMonitor() {
    }

    static void updateIndex(MachineStatusPositionIndex nextIndex) {
        index = nextIndex == null ? MachineStatusPositionIndex.EMPTY : nextIndex;
    }

    static MachineStatusPositionIndex currentIndex() {
        return index;
    }

    static void setNotificationSinkForTest(NotificationSink sink) {
        notificationSink = sink == null ? MachineStatusLogger::notifyTransition : sink;
    }

    static int activeDepthForTest() {
        ArrayList<ActivePosition> active = ACTIVE_POSITIONS.get();
        return active == null ? 0 : active.size();
    }

    public static void onServerClosed() {
        index = MachineStatusPositionIndex.EMPTY;
        ACTIVE_POSITIONS.remove();
    }

    /**
     * 在 {@code Level.setBlock} 执行前捕获监控上下文。
     * 返回 {@code null} 表示无需跟踪（无匹配记录、同坐标内层重入或变化前区块未加载）。
     */
    public static BlockChangeContext beginBlockChange(ServerLevel level, BlockPos pos) {
        MachineStatusPositionIndex entryIndex = index;
        if (entryIndex.isEmpty() || level == null || pos == null) {
            return null;
        }

        ResourceKey<Level> dimension = level.dimension();
        long posLong = pos.asLong();
        List<IndexedMachine> entryMachines = entryIndex.lookup(dimension, posLong);
        if (entryMachines == null || entryMachines.isEmpty()) {
            return null;
        }

        ArrayList<ActivePosition> active = ACTIVE_POSITIONS.get();
        if (active != null && containsActivePosition(active, dimension, posLong)) {
            // 同坐标正处于更外层 setBlock 同步调用栈中，由最外层统一比较初始态与最终态。
            return null;
        }

        LevelChunk beforeChunk = MachineStatusQuery.getLoadedChunk(level, pos);
        if (beforeChunk == null) {
            // 变化前逻辑状态为 UNLOADED：任何涉及 UNLOADED 的状态转换均静默。
            return null;
        }

        BlockState beforeState = beforeChunk.getBlockState(pos);
        // 防止原版传入的 MutableBlockPos 在后续更新中被原地修改。
        BlockPos immutablePos = pos.immutable();

        // 仅在全部前置读取成功后才压入重入栈，保证前置阶段异常时不会残留活跃记录。
        if (active == null) {
            active = new ArrayList<>(2);
            ACTIVE_POSITIONS.set(active);
        }
        active.add(new ActivePosition(dimension, posLong));
        return new BlockChangeContext(level, dimension, immutablePos, posLong, entryIndex, entryMachines, beforeState);
    }

    /**
     * 在 {@code Level.setBlock} 的 {@code finally} 块中调用：
     * 无论原版是否抛异常都无条件弹出重入状态；仅在原版正常返回时比较最终状态并推送通知。
     */
    public static void endBlockChange(BlockChangeContext context, boolean completedNormally) {
        if (context == null) {
            return;
        }
        popActivePosition(context.dimension(), context.posLong());
        if (!completedNormally) {
            return;
        }

        LevelChunk afterChunk = MachineStatusQuery.getLoadedChunk(context.level(), context.pos());
        if (afterChunk == null) {
            // 变化后为 UNLOADED，静默。
            return;
        }

        BlockState afterState = afterChunk.getBlockState(context.pos());
        if (afterState == context.beforeState()) {
            // 写入失败、目标状态未变或同步回弹（A→B→A），静默。
            return;
        }

        List<IndexedMachine> eligibleMachines = resolveEligibleMachines(context);
        if (eligibleMachines.isEmpty()) {
            return;
        }

        ParsedState beforeParsed = MachineStatusStateUtil.parse(MachineStatusQuery.serializeBlockState(context.beforeState()));
        ParsedState afterParsed = MachineStatusStateUtil.parse(MachineStatusQuery.serializeBlockState(afterState));
        NotificationSink sink = notificationSink;

        for (IndexedMachine machine : eligibleMachines) {
            MachineStatusKind oldKind = MachineStatusQuery.evaluateLoadedState(machine.parsedShutdownState(), beforeParsed);
            MachineStatusKind newKind = MachineStatusQuery.evaluateLoadedState(machine.parsedShutdownState(), afterParsed);
            if (oldKind != newKind) {
                sink.accept(machine.name(), oldKind, newKind);
            }
        }
    }

    private static List<IndexedMachine> resolveEligibleMachines(BlockChangeContext context) {
        MachineStatusPositionIndex exitIndex = index;
        if (exitIndex == context.entryIndex()) {
            return context.entryMachines();
        }
        List<IndexedMachine> exitMachines = exitIndex.lookup(context.dimension(), context.posLong());
        if (exitMachines == null || exitMachines.isEmpty()) {
            return List.of();
        }

        // 本次 setBlock 期间发生过管理操作：仅对前后同 recordId 的存活记录通知，
        // 杜绝删除后同名重建、update、move、rename 导致的跨记录身份或跨基准错误通知。
        List<IndexedMachine> matched = new ArrayList<>(Math.min(context.entryMachines().size(), exitMachines.size()));
        for (IndexedMachine entryMachine : context.entryMachines()) {
            if (containsSameRecordIdentity(exitMachines, entryMachine.recordId())) {
                matched.add(entryMachine);
            }
        }
        return matched;
    }

    private static boolean containsSameRecordIdentity(List<IndexedMachine> machines, long recordId) {
        for (IndexedMachine machine : machines) {
            if (machine.recordId() == recordId) {
                return true;
            }
        }
        return false;
    }

    private static boolean containsActivePosition(ArrayList<ActivePosition> active, ResourceKey<Level> dimension, long posLong) {
        for (int i = active.size() - 1; i >= 0; i--) {
            ActivePosition item = active.get(i);
            if (item.dimension == dimension && item.posLong == posLong) {
                return true;
            }
        }
        return false;
    }

    private static void popActivePosition(ResourceKey<Level> dimension, long posLong) {
        ArrayList<ActivePosition> active = ACTIVE_POSITIONS.get();
        if (active == null) {
            return;
        }
        for (int i = active.size() - 1; i >= 0; i--) {
            ActivePosition item = active.get(i);
            if (item.dimension == dimension && item.posLong == posLong) {
                active.remove(i);
                break;
            }
        }
        if (active.isEmpty()) {
            ACTIVE_POSITIONS.remove();
        }
    }

    private record ActivePosition(ResourceKey<Level> dimension, long posLong) {
    }

    public record BlockChangeContext(
            ServerLevel level,
            ResourceKey<Level> dimension,
            BlockPos pos,
            long posLong,
            MachineStatusPositionIndex entryIndex,
            List<IndexedMachine> entryMachines,
            BlockState beforeState
    ) {
    }
}
