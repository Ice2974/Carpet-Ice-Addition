package com.ice2974.carpeticeaddition.rules;

import com.ice2974.carpeticeaddition.settings.CarpetIceAdditionFluidSettings;
import net.minecraft.core.BlockPos;
import net.minecraft.world.level.Level;
import net.minecraft.world.level.material.Fluid;
import net.minecraft.world.level.material.Fluids;

/** 流体冻结后继续安排下一次流体刻，确保关闭规则后能恢复流动。 */
public final class FlowingFluidFreeze {
    private FlowingFluidFreeze() {
    }

    public static boolean freezeTick(Fluid fluid, Level world, BlockPos pos) {
        boolean isWater = fluid == Fluids.WATER || fluid == Fluids.FLOWING_WATER;
        boolean isLava = fluid == Fluids.LAVA || fluid == Fluids.FLOWING_LAVA;

        boolean shouldFreeze = (isWater && CarpetIceAdditionFluidSettings.waterFrozen)
                || (isLava && CarpetIceAdditionFluidSettings.lavaFrozen);
        if (!shouldFreeze) {
            return false;
        }

        Fluid currentFluid = world.getFluidState(pos).getType();
        boolean stillTarget = (isWater && (currentFluid == Fluids.WATER || currentFluid == Fluids.FLOWING_WATER))
                || (isLava && (currentFluid == Fluids.LAVA || currentFluid == Fluids.FLOWING_LAVA));

        if (stillTarget) {
            int keepAliveDelay = currentFluid.getTickDelay(world);
            world.scheduleTick(pos, currentFluid, keepAliveDelay);
        }

        return true;
    }
}
