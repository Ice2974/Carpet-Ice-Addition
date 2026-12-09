package com.ice2974.carpeticeaddition.rules;

import com.ice2974.carpeticeaddition.settings.CarpetIceAdditionSettings;
import java.util.HashMap;
import java.util.Map;
import net.minecraft.core.BlockPos;
import net.minecraft.server.level.ServerLevel;
import net.minecraft.world.level.block.LevelEvent;

public final class DelayedJukeboxStartEventManager {
    private static final Map<ServerLevel, PendingWorldEvents> PENDING_EVENTS = new HashMap<>();

    private DelayedJukeboxStartEventManager() {
    }

    public static void queueStart(ServerLevel world, BlockPos pos, int songRawId) {
        PendingWorldEvents state = PENDING_EVENTS.computeIfAbsent(world, ignored -> new PendingWorldEvents());
        BlockPos key = pos.immutable();
        // 同一位置后到的 START 事件会替换先前的 STOP 事件。
        state.startEvents.put(key, songRawId);
    }

    public static void recordStop(ServerLevel world, BlockPos pos) {
        PendingWorldEvents state = PENDING_EVENTS.get(world);
        if (state != null) {
            state.startEvents.remove(pos);
        }
    }

    public static void tick(ServerLevel world) {
        PendingWorldEvents state = PENDING_EVENTS.get(world);
        if (state == null) {
            return;
        }
        if (!CarpetIceAdditionSettings.recordWorldEventFix) {
            // 规则已关闭：丢弃 pending start，防止其在 stop 事件之后被补发造成 MC-112245 复现。
            PENDING_EVENTS.remove(world);
            return;
        }

        for (Map.Entry<BlockPos, Integer> entry : state.startEvents.entrySet()) {
            world.levelEvent(null, LevelEvent.SOUND_PLAY_JUKEBOX_SONG, entry.getKey(), entry.getValue());
        }

        PENDING_EVENTS.remove(world);
    }

    /**
     * 丢弃所有待处理事件。服务器关闭时调用，以免静态映射表继续
     * 持有已卸载的 {@link ServerLevel} 实例的强引用。
     */
    public static void clearAll() {
        PENDING_EVENTS.clear();
    }

    private static final class PendingWorldEvents {
        private final Map<BlockPos, Integer> startEvents = new HashMap<>();
    }
}
