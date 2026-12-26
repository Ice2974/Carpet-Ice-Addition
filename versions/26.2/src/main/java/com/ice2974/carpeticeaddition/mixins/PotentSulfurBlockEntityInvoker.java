package com.ice2974.carpeticeaddition.mixins;

import net.minecraft.core.BlockPos;
import net.minecraft.world.level.Level;
import net.minecraft.world.level.block.entity.PotentSulfurBlockEntity;
import org.jetbrains.annotations.Nullable;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.gen.Invoker;

/** 复用原版 {@code PotentSulfurBlockEntity#findNoxiousGasSourceBlock} 判定间歇泉有效水柱。 */
@Mixin(PotentSulfurBlockEntity.class)
public interface PotentSulfurBlockEntityInvoker {

    @Invoker("findNoxiousGasSourceBlock")
    static @Nullable BlockPos carpetIceAddition$findNoxiousGasSourceBlock(Level level, BlockPos origin) {
        throw new AssertionError();
    }
}
