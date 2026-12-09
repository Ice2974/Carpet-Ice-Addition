package com.ice2974.carpeticeaddition.command;

import com.mojang.brigadier.builder.RequiredArgumentBuilder;
import com.mojang.brigadier.context.CommandContext;
import net.minecraft.commands.CommandSourceStack;
//#if MC<260000
import net.minecraft.commands.SharedSuggestionProvider;
import net.minecraft.commands.arguments.IdentifierArgument;
import net.minecraft.resources.ResourceKey;
//#else
//$$ import net.minecraft.commands.arguments.DimensionArgument;
//#endif
import net.minecraft.resources.Identifier;

import static net.minecraft.commands.Commands.argument;

/** 掉落物清理和机器状态命令共用的维度参数入口。 */
final class CommandDimensionArgument {
    private CommandDimensionArgument() {
    }

    static RequiredArgumentBuilder<CommandSourceStack, Identifier> dimension() {
//#if MC<260000
        return argument("dimension", IdentifierArgument.id())
                .suggests((context, builder) -> SharedSuggestionProvider.suggestResource(
                        context.getSource().getServer().levelKeys().stream().map(ResourceKey::identifier),
                        builder
                ));
//#else
//$$        return argument("dimension", DimensionArgument.dimension());
//#endif
    }

    static Identifier getDimensionId(CommandContext<CommandSourceStack> context) {
//#if MC<260000
        return IdentifierArgument.getId(context, "dimension");
//#else
//$$        return context.getArgument("dimension", Identifier.class);
//#endif
    }
}
