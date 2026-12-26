package com.ice2974.carpeticeaddition.command;

import net.minecraft.ChatFormatting;

public enum MachineStatusKind {
    INVALID(0, "invalid", ChatFormatting.RED),
    RUNNING(1, "running", ChatFormatting.YELLOW),
    STOPPED(2, "stopped", ChatFormatting.GREEN),
    UNLOADED(3, "unloaded", ChatFormatting.GRAY);

    private final int sortOrder;
    private final String translationSuffix;
    private final ChatFormatting formatting;

    MachineStatusKind(int sortOrder, String translationSuffix, ChatFormatting formatting) {
        this.sortOrder = sortOrder;
        this.translationSuffix = translationSuffix;
        this.formatting = formatting;
    }

    public int sortOrder() {
        return sortOrder;
    }

    public String translationKey() {
        return "command.carpet-ice-addition.machine_status.status." + translationSuffix;
    }

    public ChatFormatting formatting() {
        return formatting;
    }
}
