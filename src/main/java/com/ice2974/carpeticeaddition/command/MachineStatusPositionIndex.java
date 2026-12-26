package com.ice2974.carpeticeaddition.command;

import com.ice2974.carpeticeaddition.command.MachineStatusConfigManager.MachineRecord;
import com.ice2974.carpeticeaddition.command.MachineStatusConfigManager.TrackedMachineRecord;
import com.ice2974.carpeticeaddition.command.MachineStatusStateUtil.ParsedState;
import it.unimi.dsi.fastutil.longs.Long2ObjectOpenHashMap;
import net.minecraft.core.BlockPos;
import net.minecraft.core.registries.Registries;
import net.minecraft.resources.Identifier;
import net.minecraft.resources.ResourceKey;
import net.minecraft.world.level.Level;

import java.util.ArrayList;
import java.util.Collection;
import java.util.Comparator;
import java.util.IdentityHashMap;
import java.util.List;
import java.util.Map;
import java.util.concurrent.atomic.AtomicLong;

/**
 * 机器监控坐标的不可变空间索引快照。
 * 按 {@code (ResourceKey<Level>, BlockPos.asLong)} 组织，支持同一维度、同一坐标登记多台机器，
 * 并通过单调递增的 {@code revision} 与每条记录的唯一 {@code recordId} 保证并发读取和身份校验一致。
 */
public final class MachineStatusPositionIndex {
    private static final AtomicLong NEXT_REVISION = new AtomicLong(1L);
    private static final Comparator<IndexedMachine> MACHINE_ORDER = Comparator
            .comparing(IndexedMachine::name, String.CASE_INSENSITIVE_ORDER)
            .thenComparing(IndexedMachine::name)
            .thenComparingLong(IndexedMachine::recordId);

    public static final MachineStatusPositionIndex EMPTY = new MachineStatusPositionIndex(0L, new IdentityHashMap<>());

    private final long revision;
    private final boolean empty;
    private final IdentityHashMap<ResourceKey<Level>, Long2ObjectOpenHashMap<List<IndexedMachine>>> byDimension;

    private MachineStatusPositionIndex(
            long revision,
            IdentityHashMap<ResourceKey<Level>, Long2ObjectOpenHashMap<List<IndexedMachine>>> byDimension
    ) {
        this.revision = revision;
        this.byDimension = byDimension;
        this.empty = byDimension.isEmpty();
    }

    public static MachineStatusPositionIndex build(Collection<TrackedMachineRecord> records) {
        long revision = NEXT_REVISION.getAndIncrement();
        if (records == null || records.isEmpty()) {
            return new MachineStatusPositionIndex(revision, new IdentityHashMap<>());
        }

        IdentityHashMap<ResourceKey<Level>, Long2ObjectOpenHashMap<List<IndexedMachine>>> mutableByDimension = new IdentityHashMap<>();
        for (TrackedMachineRecord tracked : records) {
            if (tracked == null || tracked.record() == null) {
                continue;
            }
            MachineRecord record = tracked.record();
            Identifier dimensionId = Identifier.tryParse(MachineStatusStateUtil.normalizeIdentifier(record.dimension()));
            if (dimensionId == null) {
                // 非法维度无法命中任何已加载的 ServerLevel，跳过索引条目（其逻辑状态恒为 INVALID）。
                continue;
            }

            ResourceKey<Level> dimensionKey = ResourceKey.create(Registries.DIMENSION, dimensionId);
            long posLong = BlockPos.asLong(record.x(), record.y(), record.z());
            ParsedState parsedShutdownState = MachineStatusStateUtil.parse(record.shutdownBlockState());
            IndexedMachine indexed = new IndexedMachine(
                    tracked.recordId(),
                    record.name(),
                    record.shutdownBlockState(),
                    parsedShutdownState
            );

            Long2ObjectOpenHashMap<List<IndexedMachine>> byPos =
                    mutableByDimension.computeIfAbsent(dimensionKey, key -> new Long2ObjectOpenHashMap<>());
            List<IndexedMachine> bucket = byPos.get(posLong);
            if (bucket == null) {
                bucket = new ArrayList<>(1);
                byPos.put(posLong, bucket);
            }
            bucket.add(indexed);
        }

        IdentityHashMap<ResourceKey<Level>, Long2ObjectOpenHashMap<List<IndexedMachine>>> frozenByDimension =
                new IdentityHashMap<>(mutableByDimension.size());
        for (Map.Entry<ResourceKey<Level>, Long2ObjectOpenHashMap<List<IndexedMachine>>> dimEntry : mutableByDimension.entrySet()) {
            Long2ObjectOpenHashMap<List<IndexedMachine>> sourceByPos = dimEntry.getValue();
            Long2ObjectOpenHashMap<List<IndexedMachine>> frozenByPos = new Long2ObjectOpenHashMap<>(sourceByPos.size());
            sourceByPos.long2ObjectEntrySet().fastForEach(posEntry -> {
                List<IndexedMachine> entries = posEntry.getValue();
                entries.sort(MACHINE_ORDER);
                frozenByPos.put(posEntry.getLongKey(), List.copyOf(entries));
            });
            frozenByDimension.put(dimEntry.getKey(), frozenByPos);
        }

        return new MachineStatusPositionIndex(revision, frozenByDimension);
    }

    public long revision() {
        return revision;
    }

    public boolean isEmpty() {
        return empty;
    }

    public List<IndexedMachine> lookup(ResourceKey<Level> dimension, long posLong) {
        if (empty || dimension == null) {
            return null;
        }
        Long2ObjectOpenHashMap<List<IndexedMachine>> byPos = byDimension.get(dimension);
        return byPos == null ? null : byPos.get(posLong);
    }

    public record IndexedMachine(
            long recordId,
            String name,
            String shutdownBlockState,
            ParsedState parsedShutdownState
    ) {
    }
}
