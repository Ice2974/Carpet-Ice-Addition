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

    public static boolean isVanillaWater(Fluid fluid) {
//#if MC<260400
        return fluid == Fluids.WATER || fluid == Fluids.FLOWING_WATER;
//#else
//$$         return fluid == Fluids.WATER;
//#endif
    }

    public static boolean isVanillaLava(Fluid fluid) {
//#if MC<260400
        return fluid == Fluids.LAVA || fluid == Fluids.FLOWING_LAVA;
//#else
//$$         return fluid == Fluids.LAVA;
//#endif
    }

    public static boolean freezeTick(Fluid fluid, Level world, BlockPos pos) {
        boolean isWater = isVanillaWater(fluid);
        boolean isLava = isVanillaLava(fluid);

        boolean shouldFreeze = (isWater && CarpetIceAdditionFluidSettings.waterFrozen)
                || (isLava && CarpetIceAdditionFluidSettings.lavaFrozen);
        if (!shouldFreeze) {
            return false;
        }

        Fluid currentFluid = world.getFluidState(pos).getType();
        boolean stillTarget = (isWater && isVanillaWater(currentFluid))
                || (isLava && isVanillaLava(currentFluid));

        if (stillTarget) {
            int keepAliveDelay = currentFluid.getTickDelay(world);
            world.scheduleTick(pos, currentFluid, keepAliveDelay);
        }

        return true;
    }
}
