package com.ice2974.carpeticeaddition.mixins;

import com.ice2974.carpeticeaddition.CarpetIceAdditionMod;
import com.ice2974.carpeticeaddition.settings.CarpetIceAdditionSettings;
//#if MC>=12111
import net.minecraft.world.attribute.EnvironmentAttributes;
//#endif
import net.minecraft.world.entity.player.Player;
import net.minecraft.world.item.BlockItem;
import net.minecraft.world.item.Items;
import net.minecraft.world.item.context.BlockPlaceContext;
import net.minecraft.world.level.block.state.BlockState;
import net.minecraft.world.level.block.state.properties.BlockStateProperties;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.Unique;
import org.spongepowered.asm.mixin.injection.At;
import org.spongepowered.asm.mixin.injection.Inject;
import org.spongepowered.asm.mixin.injection.ModifyArg;
import org.spongepowered.asm.mixin.injection.callback.CallbackInfoReturnable;

@Mixin(BlockItem.class)
public abstract class BlockItemEasyWaterloggedBlockPlacementMixin {
    @Unique
    private static final ThreadLocal<BlockPlaceContext> CARPET_ICE_ADDITION$PLACEMENT_CONTEXT = new ThreadLocal<>();

//#if MC<260000
    @Inject(method = "placeBlock(Lnet/minecraft/world/item/context/BlockPlaceContext;Lnet/minecraft/world/level/block/state/BlockState;)Z", at = @At("HEAD"))
//#else
//$$     @Inject(method = "placeBlock(" + "Lnet/minecraft/world/item/context/BlockPlaceContext;"
//$$                     + "Lnet/minecraft/world/level/block/state/BlockState;)Z", at = @At("HEAD"))
//#endif
    private void carpetIceAddition$cachePlacementContext(BlockPlaceContext context, BlockState state, CallbackInfoReturnable<Boolean> cir) {
        CARPET_ICE_ADDITION$PLACEMENT_CONTEXT.set(context);
    }

    @ModifyArg(
//#if MC<260000
            method = "placeBlock(Lnet/minecraft/world/item/context/BlockPlaceContext;Lnet/minecraft/world/level/block/state/BlockState;)Z",
//#else
//$$             method = "placeBlock(" + "Lnet/minecraft/world/item/context/BlockPlaceContext;"
//$$                     + "Lnet/minecraft/world/level/block/state/BlockState;)Z",
//#endif
            at = @At(
                    value = "INVOKE",
                    target = "Lnet/minecraft/world/level/Level;setBlock(Lnet/minecraft/core/BlockPos;Lnet/minecraft/world/level/block/state/BlockState;I)Z"
            ),
            index = 1
    )
    private BlockState carpetIceAddition$enableWaterlogging(BlockState state) {
        try {
            if (!CarpetIceAdditionSettings.easyWaterloggedBlockPlacement) {
                return state;
            }

            BlockPlaceContext context = CARPET_ICE_ADDITION$PLACEMENT_CONTEXT.get();
            if (context == null) {
                return state;
            }

            //#if MC>=12111
            if (context.getLevel().environmentAttributes().getValue(EnvironmentAttributes.WATER_EVAPORATES, context.getClickedPos())) {
            //#else
            //$$ if (context.getLevel().dimensionType().ultraWarm()) {
            //#endif
                return state;
            }

            Player player = context.getPlayer();
            if (player == null || !player.getOffhandItem().is(Items.WATER_BUCKET) || !state.hasProperty(BlockStateProperties.WATERLOGGED)) {
                return state;
            }

            return state.setValue(BlockStateProperties.WATERLOGGED, true);
        } catch (Throwable throwable) {
            CarpetIceAdditionMod.reportFeatureCompatibilityIssue("easyWaterloggedBlockPlacement", throwable);
            return state;
        } finally {
            CARPET_ICE_ADDITION$PLACEMENT_CONTEXT.remove();
        }
    }

//#if MC<260000
    @Inject(method = "placeBlock(Lnet/minecraft/world/item/context/BlockPlaceContext;Lnet/minecraft/world/level/block/state/BlockState;)Z", at = @At("RETURN"))
//#else
//$$     @Inject(method = "placeBlock(" + "Lnet/minecraft/world/item/context/BlockPlaceContext;"
//$$                     + "Lnet/minecraft/world/level/block/state/BlockState;)Z", at = @At("RETURN"))
//#endif
    private void carpetIceAddition$clearPlacementContext(BlockPlaceContext context, BlockState state, CallbackInfoReturnable<Boolean> cir) {
        CARPET_ICE_ADDITION$PLACEMENT_CONTEXT.remove();
    }
}
