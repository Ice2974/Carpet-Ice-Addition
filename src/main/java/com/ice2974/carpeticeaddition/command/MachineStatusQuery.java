package com.ice2974.carpeticeaddition.command;

import com.ice2974.carpeticeaddition.command.MachineStatusConfigManager.MachineRecord;
import com.ice2974.carpeticeaddition.command.MachineStatusStateUtil.ParsedState;
import com.ice2974.carpeticeaddition.translation.TranslationFormatUtil;
import net.minecraft.core.BlockPos;
import net.minecraft.core.registries.BuiltInRegistries;
import net.minecraft.core.registries.Registries;
import net.minecraft.network.chat.Component;
import net.minecraft.resources.Identifier;
import net.minecraft.resources.ResourceKey;
import net.minecraft.server.MinecraftServer;
import net.minecraft.server.level.ServerLevel;
import net.minecraft.world.level.block.state.BlockState;
import net.minecraft.world.level.chunk.LevelChunk;
//#if MC<260000
import net.minecraft.world.level.block.state.properties.Property;
//#endif

import java.util.Comparator;
//#if MC<260000
import java.util.Map;
//#endif
import java.util.stream.Collectors;

/**
 * 机器状态的公共判定、方块状态序列化与非阻塞区块读取工具。
 * 供 {@link MachineStatusCommand} 与 {@link MachineStatusMonitor} 共用，确保状态语义唯一。
 */
public final class MachineStatusQuery {
    private MachineStatusQuery() {
    }

    public static LevelChunk getLoadedChunk(ServerLevel world, BlockPos pos) {
        // 存在 FULL 加载票据时，区块的异步结果仍可能尚未完成。此处禁止等待或创建票据。
        return world.getChunkSource().getChunkNow(pos.getX() >> 4, pos.getZ() >> 4);
    }

    public static String serializeBlockState(BlockState state) {
        String blockId = BuiltInRegistries.BLOCK.getKey(state.getBlock()).toString();
//#if MC<260000
        String properties = state.getValues().entrySet().stream()
                .sorted(Map.Entry.comparingByKey(Comparator.comparing(Property::getName)))
                .map(entry -> entry.getKey().getName() + "=" + propertyValueName(entry.getKey(), entry.getValue()))
//#else
//$$         String properties = state.getValues()
//$$                 .sorted(Comparator.comparing(value -> value.property().getName()))
//$$                 .map(value -> value.property().getName() + "=" + value.valueName())
//#endif
                .collect(Collectors.joining(","));
        return properties.isEmpty() ? blockId : blockId + "[" + properties + "]";
    }

//#if MC<260000
    @SuppressWarnings({"rawtypes", "unchecked"})
    private static String propertyValueName(Property property, Comparable value) {
        return property.getName(value);
    }
//#endif

    /**
     * 对已加载区块中的当前方块状态与已解析的基准状态执行逻辑状态判定。
     * 返回值严格属于 {@link MachineStatusKind#INVALID}、{@link MachineStatusKind#RUNNING}
     * 或 {@link MachineStatusKind#STOPPED}。
     */
    public static MachineStatusKind evaluateLoadedState(ParsedState savedState, ParsedState currentState) {
        if (savedState == null || currentState == null) {
            return MachineStatusKind.INVALID;
        }
        if (!savedState.blockId().equals(currentState.blockId())) {
            return MachineStatusKind.INVALID;
        }
        if (savedState.properties().equals(currentState.properties())) {
            return MachineStatusKind.STOPPED;
        }
        return MachineStatusKind.RUNNING;
    }

    public static MachineRuntimeStatus evaluateStatus(MinecraftServer server, MachineRecord record) {
        Identifier dimensionId = Identifier.tryParse(MachineStatusStateUtil.normalizeIdentifier(record.dimension()));
        if (dimensionId == null) {
            return new MachineRuntimeStatus(
                    MachineStatusKind.INVALID,
                    Component.literal(TranslationFormatUtil.translate("command.carpet-ice-addition.machine_status.current_state.dimension_not_found")),
                    null,
                    MachineStatusIssueReason.DIMENSION_UNAVAILABLE
            );
        }

        ServerLevel world = server.getLevel(ResourceKey.create(Registries.DIMENSION, dimensionId));
        if (world == null) {
            return new MachineRuntimeStatus(
                    MachineStatusKind.INVALID,
                    Component.literal(TranslationFormatUtil.translate("command.carpet-ice-addition.machine_status.current_state.dimension_not_found")),
                    null,
                    MachineStatusIssueReason.DIMENSION_UNAVAILABLE
            );
        }

        BlockPos pos = new BlockPos(record.x(), record.y(), record.z());
        LevelChunk chunk = getLoadedChunk(world, pos);
        if (chunk == null) {
            return new MachineRuntimeStatus(
                    MachineStatusKind.UNLOADED,
                    Component.literal(TranslationFormatUtil.translate("command.carpet-ice-addition.machine_status.current_state.chunk_not_loaded")),
                    null,
                    MachineStatusIssueReason.NONE
            );
        }

        String currentStateString = serializeBlockState(chunk.getBlockState(pos));
        ParsedState savedState = MachineStatusStateUtil.parse(record.shutdownBlockState());
        ParsedState currentState = MachineStatusStateUtil.parse(currentStateString);
        MachineStatusKind kind = evaluateLoadedState(savedState, currentState);
        if (kind == MachineStatusKind.INVALID) {
            if (savedState == null || currentState == null) {
                return new MachineRuntimeStatus(
                        MachineStatusKind.INVALID,
                        Component.literal(currentStateString),
                        currentStateString,
                        MachineStatusIssueReason.INVALID_STATE
                );
            }
            MachineStatusIssueReason reason = currentState.blockId().equals("minecraft:air") && !savedState.blockId().equals("minecraft:air")
                    ? MachineStatusIssueReason.TARGET_BLOCK_MISSING
                    : MachineStatusIssueReason.BLOCK_TYPE_CHANGED;
            return new MachineRuntimeStatus(
                    MachineStatusKind.INVALID,
                    Component.literal(currentStateString),
                    currentStateString,
                    reason
            );
        }

        return new MachineRuntimeStatus(kind, Component.literal(currentStateString), currentStateString, MachineStatusIssueReason.NONE);
    }

    public enum MachineStatusIssueReason {
        NONE(null),
        DIMENSION_UNAVAILABLE("command.carpet-ice-addition.machine_status.info.reason.dimension_unavailable"),
        BLOCK_TYPE_CHANGED("command.carpet-ice-addition.machine_status.info.reason.block_type_changed"),
        TARGET_BLOCK_MISSING("command.carpet-ice-addition.machine_status.info.reason.block_missing"),
        INVALID_STATE("command.carpet-ice-addition.machine_status.info.reason.invalid_state");

        private final String translationKey;

        MachineStatusIssueReason(String translationKey) {
            this.translationKey = translationKey;
        }

        public String translationKey() {
            return this.translationKey;
        }
    }

    public record MachineRuntimeStatus(
            MachineStatusKind kind,
            Component currentStateText,
            String currentStateRaw,
            MachineStatusIssueReason reason
    ) {
    }
}
