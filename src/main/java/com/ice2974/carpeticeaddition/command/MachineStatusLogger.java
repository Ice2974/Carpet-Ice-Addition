package com.ice2974.carpeticeaddition.command;

import carpet.logging.Logger;
import carpet.logging.LoggerRegistry;
import com.ice2974.carpeticeaddition.translation.TranslationFormatUtil;
import net.minecraft.ChatFormatting;
import net.minecraft.network.chat.Component;
import net.minecraft.network.chat.MutableComponent;

/**
 * {@code machineStatus} Carpet 普通聊天栏记录器。
 * 遵循 Carpet 原生 {@code /log} 订阅与权限机制，无子选项。
 */
public final class MachineStatusLogger {
    public static final String LOGGER_NAME = "machineStatus";
    public static boolean __machineStatus;
    private static Logger logger;

    private MachineStatusLogger() {
    }

    public static void register() {
        try {
            // 无子选项且 strictOptions = true：/log machineStatus 正常切换订阅，额外子选项会被 Carpet 原生拒绝。
            logger = new Logger(MachineStatusLogger.class.getField("__machineStatus"), LOGGER_NAME, null, null, true);
            LoggerRegistry.registerLogger(LOGGER_NAME, logger);
        } catch (ReflectiveOperationException exception) {
//#if MC<260000
            throw new IllegalStateException("Unable to register machineStatus logger", exception);
//#else
//$$             throw new IllegalStateException(exception);
//#endif
        }
    }

    public static void onServerClosed() {
        // Carpet 的 LoggerRegistry.stopLoggers() 不会重置加速布尔字段，关服时显式归零避免跨生命周期残留。
        __machineStatus = false;
        logger = null;
        MachineStatusMonitor.onServerClosed();
    }

    public static boolean active() {
        return __machineStatus && logger != null;
    }

    public static void notifyTransition(String machineName, MachineStatusKind oldKind, MachineStatusKind newKind) {
        if (!active()) {
            return;
        }
        Logger current = logger;
        if (current == null) {
            return;
        }
        current.log(() -> new Component[]{formatTransitionMessage(machineName, oldKind, newKind)});
    }

    static MutableComponent formatTransitionMessage(
            String machineName,
            MachineStatusKind oldKind,
            MachineStatusKind newKind
    ) {
        MutableComponent line = Component.literal(
                TranslationFormatUtil.translate("logger.carpet-ice-addition.machine_status.prefix")
        ).withStyle(ChatFormatting.GOLD);
        line.append(Component.literal(" ").withStyle(ChatFormatting.GRAY));
        line.append(Component.literal(machineName).withStyle(ChatFormatting.WHITE));
        line.append(Component.literal(
                TranslationFormatUtil.translate("logger.carpet-ice-addition.machine_status.separator")
        ).withStyle(ChatFormatting.GRAY));
        line.append(Component.literal(TranslationFormatUtil.translate(oldKind.translationKey())).withStyle(oldKind.formatting()));
        line.append(Component.literal(
                TranslationFormatUtil.translate("logger.carpet-ice-addition.machine_status.arrow")
        ).withStyle(ChatFormatting.GRAY));
        line.append(Component.literal(TranslationFormatUtil.translate(newKind.translationKey())).withStyle(newKind.formatting()));
        return line;
    }
}
