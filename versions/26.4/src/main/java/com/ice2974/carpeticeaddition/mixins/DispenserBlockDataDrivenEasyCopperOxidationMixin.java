package com.ice2974.carpeticeaddition.mixins;

import com.ice2974.carpeticeaddition.rules.EasyCopperOxidationHelper;
import com.ice2974.carpeticeaddition.settings.CarpetIceAdditionSettings;
import com.llamalad7.mixinextras.injector.wrapoperation.Operation;
import com.llamalad7.mixinextras.injector.wrapoperation.WrapOperation;
import net.minecraft.core.Direction;
import net.minecraft.core.dispenser.BlockSource;
import net.minecraft.core.dispenser.DispenseBehavior;
import net.minecraft.world.item.ItemStack;
import net.minecraft.world.item.Items;
import net.minecraft.world.level.block.DispenserBlock;
import net.minecraft.world.level.block.DropperBlock;
import net.minecraft.world.level.block.LevelEvent;
import net.minecraft.world.level.block.entity.DropperBlockEntity;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.injection.At;

@Mixin(DispenserBlock.class)
public abstract class DispenserBlockDataDrivenEasyCopperOxidationMixin {
    @WrapOperation(
            method = "dispenseFrom",
            at = @At(
                    value = "INVOKE",
                    target = "Lnet/minecraft/core/dispenser/DispenseBehavior;dispense(Ljava/lang/Iterable;Lnet/minecraft/core/dispenser/BlockSource;Lnet/minecraft/world/item/ItemStack;)Lnet/minecraft/world/item/ItemStack;"
            )
    )
    private ItemStack carpetIceAddition$tryOxidizeCopper(Iterable<DispenseBehavior> behaviors,
                                                         BlockSource source, ItemStack stack,
                                                         Operation<ItemStack> original) {
        // 26.4 中 DropperBlock 复用 DispenserBlock#dispenseFrom，投掷器需直接交还原版行为列表。
        if ((Object) this instanceof DropperBlock
                || source.blockEntity() instanceof DropperBlockEntity
                || !CarpetIceAdditionSettings.easyCopperOxidation
                || !EasyCopperOxidationHelper.isWaterBottle(stack)) {
            return original.call(behaviors, source, stack);
        }

        Direction facing = source.state().getValue(DispenserBlock.FACING);
        if (!EasyCopperOxidationHelper.tryOxidize(source.level(), source.pos().relative(facing))) {
            return original.call(behaviors, source, stack);
        }

        // 原版的余物处理会消耗一件物品、发射放不进库存的空瓶，当前 26.4 实现恒返回 Success；使用 instanceof 避免硬转风险。
        DispenseBehavior.DispenseResult result = DispenseBehavior.consumeWithRemainder(
                source, stack, new ItemStack(Items.GLASS_BOTTLE));
        DispenseBehavior.playDefaultAnimation(source, facing);
        source.level().levelEvent(LevelEvent.SOUND_DISPENSER_DISPENSE, source.pos(), 0);
        return result instanceof DispenseBehavior.DispenseResult.Success success ? success.remaining() : stack;
    }
}
