package com.ice2974.carpeticeaddition.command;

import com.ice2974.carpeticeaddition.command.MachineStatusStateUtil.ParsedState;
import net.minecraft.ChatFormatting;
import net.minecraft.SharedConstants;
import net.minecraft.server.Bootstrap;
import net.minecraft.world.level.block.Blocks;
import net.minecraft.world.level.block.LeverBlock;
import net.minecraft.world.level.block.RedStoneWireBlock;
import net.minecraft.world.level.block.state.BlockState;
import org.junit.jupiter.api.BeforeAll;
import org.junit.jupiter.api.Test;

import static org.junit.jupiter.api.Assertions.assertEquals;

class MachineStatusQueryTest {
    @BeforeAll
    static void bootstrapMinecraft() {
        SharedConstants.tryDetectVersion();
        Bootstrap.bootStrap();
    }

    @Test
    void statusKindFormattingMatchesExistingColors() {
        assertEquals(ChatFormatting.RED, MachineStatusKind.INVALID.formatting());
        assertEquals(ChatFormatting.YELLOW, MachineStatusKind.RUNNING.formatting());
        assertEquals(ChatFormatting.GREEN, MachineStatusKind.STOPPED.formatting());
        assertEquals(ChatFormatting.GRAY, MachineStatusKind.UNLOADED.formatting());
    }

    @Test
    void serializeBlockStateProducesSortedPropertiesAndPlainId() {
        assertEquals("minecraft:stone", MachineStatusQuery.serializeBlockState(Blocks.STONE.defaultBlockState()));
        BlockState lever = Blocks.LEVER.defaultBlockState().setValue(LeverBlock.POWERED, true);
        assertEquals(
                "minecraft:lever[face=wall,facing=north,powered=true]",
                MachineStatusQuery.serializeBlockState(lever)
        );
    }

    @Test
    void evaluateLoadedStateMatchesAllLogicalStatuses() {
        ParsedState savedLeverOff = MachineStatusStateUtil.parse("minecraft:lever[face=wall,facing=north,powered=false]");
        ParsedState currentLeverOff = MachineStatusStateUtil.parse("minecraft:lever[face=wall,facing=north,powered=false]");
        ParsedState currentLeverOn = MachineStatusStateUtil.parse("minecraft:lever[face=wall,facing=north,powered=true]");
        ParsedState currentStone = MachineStatusStateUtil.parse("minecraft:stone");

        assertEquals(MachineStatusKind.STOPPED, MachineStatusQuery.evaluateLoadedState(savedLeverOff, currentLeverOff));
        assertEquals(MachineStatusKind.RUNNING, MachineStatusQuery.evaluateLoadedState(savedLeverOff, currentLeverOn));
        assertEquals(MachineStatusKind.INVALID, MachineStatusQuery.evaluateLoadedState(savedLeverOff, currentStone));
        assertEquals(MachineStatusKind.INVALID, MachineStatusQuery.evaluateLoadedState(null, currentLeverOff));
        assertEquals(MachineStatusKind.INVALID, MachineStatusQuery.evaluateLoadedState(savedLeverOff, null));

        // 红石线不同非零信号强度均判定为 RUNNING
        ParsedState wireOff = MachineStatusStateUtil.parse(MachineStatusQuery.serializeBlockState(
                Blocks.REDSTONE_WIRE.defaultBlockState().setValue(RedStoneWireBlock.POWER, 0)));
        ParsedState wire15 = MachineStatusStateUtil.parse(MachineStatusQuery.serializeBlockState(
                Blocks.REDSTONE_WIRE.defaultBlockState().setValue(RedStoneWireBlock.POWER, 15)));
        ParsedState wire10 = MachineStatusStateUtil.parse(MachineStatusQuery.serializeBlockState(
                Blocks.REDSTONE_WIRE.defaultBlockState().setValue(RedStoneWireBlock.POWER, 10)));
        assertEquals(MachineStatusKind.RUNNING, MachineStatusQuery.evaluateLoadedState(wireOff, wire15));
        assertEquals(MachineStatusKind.RUNNING, MachineStatusQuery.evaluateLoadedState(wireOff, wire10));
    }
}
