package ice_and_snow_recipes;

import com.mojang.brigadier.builder.LiteralArgumentBuilder;
import net.fabricmc.api.ModInitializer;
import net.fabricmc.fabric.api.command.v2.CommandRegistrationCallback;
import net.minecraft.commands.Commands;
import net.minecraft.commands.CommandSourceStack;
import net.minecraft.core.registries.BuiltInRegistries;
import net.minecraft.network.chat.Component;
import net.minecraft.server.level.ServerPlayer;
import net.minecraft.world.inventory.ContainerInput;
import net.minecraft.world.inventory.StonecutterMenu;
import net.minecraft.world.item.Item;
import net.minecraft.world.item.ItemStack;
import net.minecraft.world.item.Items;

import java.util.function.Function;

/** 仅在隔离测试服中操作原版菜单，返回点击后的光标和输入槽快照。 */
public final class RecipeMenuProbe implements ModInitializer {
    @Override
    public void onInitialize() {
        CommandRegistrationCallback.EVENT.register((dispatcher, registries, environment) ->
            dispatcher.register(Commands.literal("recipe_menu_probe")
                .then(action("ice", player -> craft(player, 4)))
                .then(action("short", player -> craft(player, 3)))
                .then(action("cut0", player -> cut(player, Items.SNOW_BRICKS, 0)))
                .then(action("cut1", player -> cut(player, Items.SNOW_BRICKS, 1)))
                .then(action("cut2", player -> cut(player, Items.SNOW_BRICKS, 2)))
                .then(action("snow", player -> cut(player, Items.SNOW_BLOCK, 0)))));
    }

    private static LiteralArgumentBuilder<CommandSourceStack> action(String name, Function<ServerPlayer, String> run) {
        return Commands.literal(name).executes(ctx -> {
            var source = ctx.getSource();
            String result = run.apply(source.getPlayerOrException());
            source.sendSuccess(() -> Component.literal(result), false);
            return 1;
        });
    }

    private static String stack(ItemStack item) {
        return item.isEmpty() ? "-" : BuiltInRegistries.ITEM.getKey(item.getItem()) + "*" + item.getCount();
    }

    private static String craft(ServerPlayer player, int count) {
        var menu = player.inventoryMenu;
        var grid = menu.getCraftSlots();
        try {
            for (int i = 0; i < count; i++) {
                grid.setItem(i, new ItemStack(Items.ICICLE));
            }
            menu.slotsChanged(grid);
            String preview = stack(menu.getResultSlot().getItem());
            menu.clicked(0, 0, ContainerInput.PICKUP, player);
            String result = preview + " " + stack(menu.getCarried());
            for (int i = 0; i < 4; i++) {
                result += " " + stack(grid.getItem(i));
            }
            return result;
        } finally {
            menu.setCarried(ItemStack.EMPTY);
            grid.clearContent();
            menu.slotsChanged(grid);
        }
    }

    private static String cut(ServerPlayer player, Item input, int index) {
        var level = player.level();
        var pos = player.blockPosition().east();
        player.openMenu(level.getBlockState(pos).getMenuProvider(level, pos));
        try {
            var menu = (StonecutterMenu) player.containerMenu;
            menu.container.setItem(0, new ItemStack(input, 2));
            int size = menu.getVisibleRecipes().size();
            if (index < size) {
                menu.clickMenuButton(player, index);
            }
            String preview = stack(menu.getSlot(StonecutterMenu.RESULT_SLOT).getItem());
            menu.clicked(StonecutterMenu.RESULT_SLOT, 0, ContainerInput.PICKUP, player);
            String result = size + " " + preview + " " + stack(menu.getCarried()) + " " + stack(menu.getInputItem());
            menu.setCarried(ItemStack.EMPTY);
            menu.container.clearContent();
            return result;
        } finally {
            player.closeContainer();
        }
    }
}
