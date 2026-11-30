// Version: 1.0.0
//
// 1.0.0 (2026-11-29): initial version. "/closest <block>" scans a 120-block radius (Euclidean,
// all loaded chunks regardless of line of sight) around the command source and reports the
// nearest matching block's coordinates and distance. Suggestions are drawn from every registered
// block id (vanilla + modded), so modded ores (e.g. Immersive Engineering) autocomplete too.
// Deliberately only scans already-loaded chunks (ServerChunkCache#getChunkNow) rather than
// forcing generation of unexplored chunks within the radius, to avoid a synchronous world-gen
// stall on the server thread.
package com.muncraft.closestfinder;

import com.mojang.brigadier.CommandDispatcher;
import com.mojang.brigadier.context.CommandContext;
import com.mojang.brigadier.suggestion.Suggestions;
import com.mojang.brigadier.suggestion.SuggestionsBuilder;

import net.minecraft.commands.CommandSourceStack;
import net.minecraft.commands.Commands;
import net.minecraft.commands.SharedSuggestionProvider;
import net.minecraft.commands.arguments.ResourceLocationArgument;
import net.minecraft.core.BlockPos;
import net.minecraft.core.registries.BuiltInRegistries;
import net.minecraft.network.chat.Component;
import net.minecraft.resources.ResourceLocation;
import net.minecraft.server.level.ServerLevel;
import net.minecraft.world.level.block.Block;
import net.minecraft.world.level.chunk.ChunkAccess;
import net.minecraft.world.phys.Vec3;

import java.util.concurrent.CompletableFuture;

public final class ClosestCommand {

    private static final int RADIUS = 120;
    private static final String BLOCK_ARG = "block";

    private ClosestCommand() {
    }

    public static void register(CommandDispatcher<CommandSourceStack> dispatcher) {
        dispatcher.register(Commands.literal("closest")
                .requires(source -> source.hasPermission(0))
                .then(Commands.argument(BLOCK_ARG, ResourceLocationArgument.id())
                        .suggests(ClosestCommand::suggestBlocks)
                        .executes(ClosestCommand::run)));
    }

    private static CompletableFuture<Suggestions> suggestBlocks(CommandContext<CommandSourceStack> context,
                                                                  SuggestionsBuilder builder) {
        return SharedSuggestionProvider.suggestResource(BuiltInRegistries.BLOCK.keySet(), builder);
    }

    private static int run(CommandContext<CommandSourceStack> context) {
        CommandSourceStack source = context.getSource();
        ResourceLocation blockId = ResourceLocationArgument.getId(context, BLOCK_ARG);

        if (!BuiltInRegistries.BLOCK.containsKey(blockId)) {
            source.sendFailure(Component.literal("Unknown block type: " + blockId));
            return 0;
        }
        Block target = BuiltInRegistries.BLOCK.get(blockId);

        ServerLevel level = source.getLevel();
        Vec3 originVec = source.getPosition();
        BlockPos origin = BlockPos.containing(originVec);

        int loopMinY = Math.max(level.getMinBuildHeight(), origin.getY() - RADIUS);
        int loopMaxY = Math.min(level.getMaxBuildHeight() - 1, origin.getY() + RADIUS);
        long radiusSq = (long) RADIUS * RADIUS;

        int minChunkX = (origin.getX() - RADIUS) >> 4;
        int maxChunkX = (origin.getX() + RADIUS) >> 4;
        int minChunkZ = (origin.getZ() - RADIUS) >> 4;
        int maxChunkZ = (origin.getZ() + RADIUS) >> 4;

        BlockPos.MutableBlockPos closest = null;
        long closestDistSq = Long.MAX_VALUE;

        for (int cx = minChunkX; cx <= maxChunkX; cx++) {
            int chunkMinX = Math.max(cx << 4, origin.getX() - RADIUS);
            int chunkMaxX = Math.min((cx << 4) + 15, origin.getX() + RADIUS);

            for (int cz = minChunkZ; cz <= maxChunkZ; cz++) {
                ChunkAccess chunk = level.getChunkSource().getChunkNow(cx, cz);
                if (chunk == null) {
                    continue;
                }
                int chunkMinZ = Math.max(cz << 4, origin.getZ() - RADIUS);
                int chunkMaxZ = Math.min((cz << 4) + 15, origin.getZ() + RADIUS);

                for (int x = chunkMinX; x <= chunkMaxX; x++) {
                    long dx = (long) (x - origin.getX()) * (x - origin.getX());
                    if (dx > radiusSq) {
                        continue;
                    }
                    for (int z = chunkMinZ; z <= chunkMaxZ; z++) {
                        long dz = (long) (z - origin.getZ()) * (z - origin.getZ());
                        if (dx + dz > radiusSq) {
                            continue;
                        }
                        for (int y = loopMinY; y <= loopMaxY; y++) {
                            long dy = (long) (y - origin.getY()) * (y - origin.getY());
                            long distSq = dx + dy + dz;
                            if (distSq > radiusSq || distSq >= closestDistSq) {
                                continue;
                            }
                            BlockPos pos = new BlockPos(x, y, z);
                            if (chunk.getBlockState(pos).is(target)) {
                                closestDistSq = distSq;
                                closest = new BlockPos.MutableBlockPos(x, y, z);
                            }
                        }
                    }
                }
            }
        }

        if (closest == null) {
            source.sendFailure(Component.literal(
                    "No " + blockId + " found within " + RADIUS + " blocks."));
            return 0;
        }

        double distance = Math.sqrt(closestDistSq);
        BlockPos finalPos = closest.immutable();
        source.sendSuccess(() -> Component.literal(String.format(
                "Closest %s: (%d, %d, %d) — %.1f blocks away",
                blockId, finalPos.getX(), finalPos.getY(), finalPos.getZ(), distance)), false);
        return 1;
    }
}
