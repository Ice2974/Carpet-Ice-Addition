//#if MC>=12103
package com.ice2974.carpeticeaddition.mixins;

import com.ice2974.carpeticeaddition.rules.CraftableCoralCraftingRefresher;
import net.minecraft.world.Container;
import net.minecraft.world.inventory.CraftingMenu;
import org.spongepowered.asm.mixin.Mixin;

/** 通过原版输入槽和 slotsChanged 刷新工作台结果。输入栏位于父类，避免通过 @Shadow 从工作台类访问。 */
@Mixin(CraftingMenu.class)
public abstract class CraftingMenuCraftableCoralBlocksMixin implements CraftableCoralCraftingRefresher {
    @Override
    public void carpetIceAddition$refreshCraftingResult() {
        CraftingMenu self = (CraftingMenu) (Object) this;
        Container craftingInventory = self.getInputGridSlots().isEmpty() ? null : self.getInputGridSlots().get(0).container;
        if (craftingInventory != null) {
            self.slotsChanged(craftingInventory);
        }
    }
}
//#endif
