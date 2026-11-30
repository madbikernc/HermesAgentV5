// Version: 1.0.0
//
// 1.0.0 (2026-11-29): initial version. Parses the player's own chat feed for the exact system
// messages ClosestCommand (services/minecraft-closest-finder) sends back for "/closest <block>",
// so the resource pointer in AxisHudOverlay has something to point at without any networking or
// coupling between the two mods -- this mod only ever reads text the server already sends to
// vanilla clients. A failed search ("No X found...") clears the last result rather than leaving a
// stale pointer up. If the two message formats ever diverge, update both patterns here to match.
package com.muncraft.axishud;

import net.minecraft.client.Minecraft;
import net.minecraft.core.BlockPos;
import net.minecraft.resources.ResourceKey;
import net.minecraft.world.level.Level;

import java.util.regex.Matcher;
import java.util.regex.Pattern;

public final class ClosestResultTracker {

    private static final Pattern SUCCESS = Pattern.compile(
            "^Closest ([a-z0-9_.\\-]+:[a-z0-9_./\\-]+): \\((-?\\d+), (-?\\d+), (-?\\d+)\\) — ([0-9.]+) blocks away$");
    private static final Pattern FAILURE = Pattern.compile(
            "^No ([a-z0-9_.\\-]+:[a-z0-9_./\\-]+) found within \\d+ blocks\\.$");

    private static volatile Result lastResult;

    private ClosestResultTracker() {
    }

    public static void onSystemMessage(String text) {
        Matcher success = SUCCESS.matcher(text);
        if (success.matches()) {
            Minecraft mc = Minecraft.getInstance();
            if (mc.level == null) {
                return;
            }
            BlockPos pos = new BlockPos(
                    Integer.parseInt(success.group(2)),
                    Integer.parseInt(success.group(3)),
                    Integer.parseInt(success.group(4)));
            lastResult = new Result(success.group(1), pos, mc.level.dimension());
            return;
        }
        if (FAILURE.matcher(text).matches()) {
            lastResult = null;
        }
    }

    public static Result getLastResult() {
        return lastResult;
    }

    public record Result(String blockId, BlockPos pos, ResourceKey<Level> dimension) {
    }
}
