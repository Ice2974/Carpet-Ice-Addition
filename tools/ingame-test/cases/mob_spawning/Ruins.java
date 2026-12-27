package mob_spawning;

import java.util.HashMap;
import java.util.List;
import net.fabricmc.api.ModInitializer;
import net.fabricmc.fabric.api.command.v2.CommandRegistrationCallback;
import net.minecraft.commands.Commands;
import net.minecraft.core.BlockPos;
import net.minecraft.core.registries.Registries;
import net.minecraft.network.chat.Component;
import net.minecraft.resources.Identifier;
import net.minecraft.server.level.ServerLevel;
import net.minecraft.world.entity.MobCategory;
import net.minecraft.world.level.NaturalSpawner;
import net.minecraft.world.level.block.Rotation;
import net.minecraft.world.level.levelgen.structure.BuiltinStructures;
import net.minecraft.world.level.levelgen.structure.StructureStart;
import net.minecraft.world.level.levelgen.structure.pieces.PiecesContainer;
import net.minecraft.world.level.levelgen.structure.structures.OceanRuinPieces;
import net.minecraft.world.level.levelgen.structure.structures.OceanRuinStructure;

public final class Ruins implements ModInitializer {
    @Override
    public void onInitialize() {
        CommandRegistrationCallback.EVENT.register((dispatcher, access, env) -> {
            for (boolean cold : new boolean[]{true, false}) {
                dispatcher.register(Commands.literal(cold ? "ruins_probe_cold" : "ruins_probe_warm").executes(context -> {
                    var source = context.getSource();
                    String result = sample(source.getLevel(), BlockPos.containing(source.getPosition()), cold);
                    source.sendSuccess(() -> Component.literal(result), false);
                    return 1;
                }));
            }
        });
    }

    private static String sample(ServerLevel level, BlockPos pos, boolean cold) {
        var chunk = level.getChunkAt(pos);
        var manager = level.structureManager();
        var key = cold ? BuiltinStructures.OCEAN_RUIN_COLD : BuiltinStructures.OCEAN_RUIN_WARM;
        var ruin = level.registryAccess().lookupOrThrow(Registries.STRUCTURE).getOrThrow(key).value();
        var piece = new OceanRuinPieces.OceanRuinPiece(level.getStructureManager(),
                Identifier.withDefaultNamespace(cold ? "underwater_ruin/brick_1" : "underwater_ruin/warm_1"),
                new BlockPos((pos.getX() & ~15) + 1, pos.getY() - 1, pos.getZ() - 3), Rotation.NONE, 1.0F,
                cold ? OceanRuinStructure.Type.COLD : OceanRuinStructure.Type.WARM, false);
        var start = new StructureStart(ruin, chunk.getPos(), 0, new PiecesContainer(List.of(piece)));
        var baseline = level.getChunkSource().getGenerator().getMobsAt(
                level.getBiome(pos), manager, MobCategory.MONSTER, pos);
        var starts = new HashMap<>(chunk.getAllStarts());
        var refs = new HashMap<>(chunk.getAllReferences());
        if (starts.containsKey(ruin) || refs.containsKey(ruin)) {
            throw new IllegalStateException("测试区块已有废墟");
        }
        try {
            // 超平坦世界没有结构索引。只登记片段，不放置模板，排除遗迹自带的溺尸。
            chunk.setStartForStructure(ruin, start);
            chunk.addReferenceForStructure(ruin, chunk.getPos().toLong());
            boolean inside = manager.getStructureWithPieceAt(pos, ruin).isValid();
            var table = level.getChunkSource().getGenerator().getMobsAt(
                    level.getBiome(pos), manager, MobCategory.MONSTER, pos);
            boolean vanilla = table.unwrap().equals(baseline.unwrap());

            // 限定候选位置，防止群体生成跨过片段边界。生成实体由 Python 从世界中独立核对。
            int[] spawned = {0};
            for (int i = 0; i < 512 && spawned[0] == 0; i++) {
                NaturalSpawner.spawnCategoryForPosition(MobCategory.MONSTER, level, chunk, pos,
                        (type, at, ignored) -> Math.abs(at.getX() - pos.getX()) <= 2
                                && Math.abs(at.getZ() - pos.getZ()) <= 2
                                && manager.getStructureWithPieceAt(at, ruin).isValid() == inside,
                        (mob, ignored) -> spawned[0]++);
            }
            return "inside=" + inside + " vanilla=" + vanilla + " spawned=" + (spawned[0] > 0);
        } finally {
            chunk.setAllStarts(starts);
            chunk.setAllReferences(refs);
        }
    }
}
