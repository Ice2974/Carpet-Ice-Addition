package com.ice2974.carpeticeaddition.mixins;

import com.ice2974.carpeticeaddition.CarpetIceAdditionMod;
import com.ice2974.carpeticeaddition.command.MachineStatusLogger;
import com.ice2974.carpeticeaddition.command.MachineStatusMonitor;
import com.llamalad7.mixinextras.injector.wrapmethod.WrapMethod;
import com.llamalad7.mixinextras.injector.wrapoperation.Operation;
import net.minecraft.core.BlockPos;
import net.minecraft.server.level.ServerLevel;
import net.minecraft.world.level.Level;
import net.minecraft.world.level.block.state.BlockState;
import org.spongepowered.asm.mixin.Mixin;

/**
 * 监听服务端 {@link Level#setBlock(BlockPos, BlockState, int, int)} 方块状态写入，
 * 驱动 {@code machineStatus} 记录器的事件推送。
 *
 * <p><strong>注入点核实（当前分支全部 13 个受支持版本逐一字节码核实）</strong>：
 * {@code Level#setBlock(BlockPos, BlockState, int, int)} 是服务端实时方块修改的总入口
 * （玩家交互、破坏与放置、红石、活塞、{@code /setblock}、{@code /fill} 含 {@code fillUpdates=false}、
 * 爆炸与流体等均汇入此处，区块加载/卸载与世界生成不经过此处），在 1.21.1–26.4 全版本同名同签名
 * 且 {@link ServerLevel} 未覆写。</p>
 *
 * <p><strong>异常纪律与原版隔离</strong>：仅在有在线订阅者且为 {@link ServerLevel} 时尝试捕获上下文；
 * 前置与后置逻辑均以独立 {@code try/catch} 隔离上报，{@code original.call} 在任一路径下严格执行一次
 * 且位于捕获范围之外，原版返回值与原版异常均原样传递。</p>
 */
@Mixin(Level.class)
public abstract class LevelMachineStatusMonitorMixin {

    @WrapMethod(method = "setBlock(Lnet/minecraft/core/BlockPos;Lnet/minecraft/world/level/block/state/BlockState;II)Z")
    private boolean carpetIceAddition$monitorMachineStatus(
            BlockPos pos,
            BlockState state,
            int flags,
            int recursionLeft,
            Operation<Boolean> original
    ) {
        if (!MachineStatusLogger.active() || !((Object) this instanceof ServerLevel serverLevel)) {
            return original.call(pos, state, flags, recursionLeft);
        }

        MachineStatusMonitor.BlockChangeContext context = null;
        try {
            context = MachineStatusMonitor.beginBlockChange(serverLevel, pos);
        } catch (Throwable throwable) {
            CarpetIceAdditionMod.reportFeatureCompatibilityIssue("machineStatusLogger", throwable);
        }

        if (context == null) {
            return original.call(pos, state, flags, recursionLeft);
        }

        boolean completedNormally = false;
        try {
            boolean result = original.call(pos, state, flags, recursionLeft);
            completedNormally = true;
            return result;
        } finally {
            try {
                MachineStatusMonitor.endBlockChange(context, completedNormally);
            } catch (Throwable throwable) {
                CarpetIceAdditionMod.reportFeatureCompatibilityIssue("machineStatusLogger", throwable);
            }
        }
    }
}
