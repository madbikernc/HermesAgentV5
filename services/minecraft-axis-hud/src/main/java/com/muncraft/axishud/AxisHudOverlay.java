// Version: 1.1.0
//
// 1.1.0 (2026-11-29): added a second dial right next to the axis gizmo that points at the
// resource found by the player's last successful "/closest" command (ClosestResultTracker),
// using the same inverse-camera-rotation projection as the axis arrows so it reads as part of the
// same widget. Refactored the shared "project a direction, draw a dotted ray, draw its label"
// logic out of drawAxis() into drawDottedRay() so both widgets use one implementation. Skips
// drawing the pointer entirely if no "/closest" has succeeded yet this session, or if the
// recorded result was found in a different dimension than the one the player is in now.
//
// 1.0.0 (2026-11-29): initial version. Two pieces, both anchored at the same top-left HUD
// position: (1) the player's X/Y/Z coordinates as three lines of color-coded text, and (2) a
// small rotating 3-axis gizmo below it -- each axis drawn as a dotted line from a center point,
// using the inverse camera rotation to project the world's +X/+Y/+Z unit vectors onto the screen
// plane, so the gizmo always shows which way each positive axis points from the current view
// (the same idea as the orientation widget in the corner of a 3D modeling viewport). Axis colors
// match the coordinate text: X=red, Y=green, Z=blue.
package com.muncraft.axishud;

import net.minecraft.client.DeltaTracker;
import net.minecraft.client.Minecraft;
import net.minecraft.client.gui.Font;
import net.minecraft.client.gui.GuiGraphics;
import net.minecraft.client.gui.LayeredDraw;
import net.minecraft.network.chat.Component;
import net.minecraft.world.entity.player.Player;
import net.minecraft.world.phys.Vec3;
import org.joml.Quaternionf;
import org.joml.Vector3f;

public final class AxisHudOverlay implements LayeredDraw.Layer {

    private static final int COLOR_X = 0xFFFF5555;
    private static final int COLOR_Y = 0xFF55FF55;
    private static final int COLOR_Z = 0xFF5599FF;
    private static final int COLOR_POINTER = 0xFFFFD700;

    private static final int TEXT_X = 6;
    private static final int TEXT_Y = 6;
    private static final int LINE_HEIGHT = 10;

    private static final int GIZMO_CENTER_X = 40;
    private static final int GIZMO_CENTER_Y = TEXT_Y + 3 * LINE_HEIGHT + 34;
    private static final int GIZMO_RADIUS = 28;
    private static final int RAY_STEPS = 12;

    private static final int POINTER_CENTER_X = GIZMO_CENTER_X + GIZMO_RADIUS * 2 + 24;
    private static final int POINTER_CENTER_Y = GIZMO_CENTER_Y;
    private static final int POINTER_RADIUS = GIZMO_RADIUS;

    @Override
    public void render(GuiGraphics guiGraphics, DeltaTracker deltaTracker) {
        Minecraft mc = Minecraft.getInstance();
        Player player = mc.player;
        if (player == null || mc.level == null || mc.options.hideGui) {
            return;
        }

        Vec3 pos = player.getPosition(deltaTracker.getGameTimeDeltaPartialTick(true));
        drawCoordinates(guiGraphics, mc.font, pos);

        Quaternionf viewRotation = new Quaternionf(mc.gameRenderer.getMainCamera().rotation()).conjugate();
        drawAxisGizmo(guiGraphics, viewRotation);
        drawResourcePointer(guiGraphics, mc, viewRotation, pos);
    }

    private void drawCoordinates(GuiGraphics guiGraphics, Font font, Vec3 pos) {
        guiGraphics.drawString(font, Component.literal(String.format("X: %.2f", pos.x)),
                TEXT_X, TEXT_Y, COLOR_X, true);
        guiGraphics.drawString(font, Component.literal(String.format("Y: %.2f", pos.y)),
                TEXT_X, TEXT_Y + LINE_HEIGHT, COLOR_Y, true);
        guiGraphics.drawString(font, Component.literal(String.format("Z: %.2f", pos.z)),
                TEXT_X, TEXT_Y + 2 * LINE_HEIGHT, COLOR_Z, true);
    }

    private void drawAxisGizmo(GuiGraphics guiGraphics, Quaternionf viewRotation) {
        drawDottedRay(guiGraphics, viewRotation.transform(new Vector3f(1, 0, 0)),
                GIZMO_CENTER_X, GIZMO_CENTER_Y, GIZMO_RADIUS, COLOR_X, "X");
        drawDottedRay(guiGraphics, viewRotation.transform(new Vector3f(0, 1, 0)),
                GIZMO_CENTER_X, GIZMO_CENTER_Y, GIZMO_RADIUS, COLOR_Y, "Y");
        drawDottedRay(guiGraphics, viewRotation.transform(new Vector3f(0, 0, 1)),
                GIZMO_CENTER_X, GIZMO_CENTER_Y, GIZMO_RADIUS, COLOR_Z, "Z");

        guiGraphics.fill(GIZMO_CENTER_X - 1, GIZMO_CENTER_Y - 1, GIZMO_CENTER_X + 2, GIZMO_CENTER_Y + 2,
                0xFFFFFFFF);
    }

    private void drawResourcePointer(GuiGraphics guiGraphics, Minecraft mc, Quaternionf viewRotation, Vec3 playerPos) {
        ClosestResultTracker.Result result = ClosestResultTracker.getLastResult();
        if (result == null || !mc.level.dimension().equals(result.dimension())) {
            return;
        }

        Vec3 target = Vec3.atCenterOf(result.pos());
        Vec3 diff = target.subtract(playerPos);
        double length = diff.length();
        if (length < 0.01) {
            return;
        }

        Vector3f direction = new Vector3f((float) (diff.x / length), (float) (diff.y / length), (float) (diff.z / length));
        Vector3f projected = viewRotation.transform(direction);

        guiGraphics.fill(POINTER_CENTER_X - 1, POINTER_CENTER_Y - 1, POINTER_CENTER_X + 2, POINTER_CENTER_Y + 2,
                0xFFFFFFFF);

        String blockId = result.blockId();
        String shortName = blockId.substring(blockId.indexOf(':') + 1);
        String label = String.format("%s (%.0fm)", shortName, length);
        drawDottedRay(guiGraphics, projected, POINTER_CENTER_X, POINTER_CENTER_Y, POINTER_RADIUS, COLOR_POINTER, label);
    }

    /** Draws a dotted ray from (centerX, centerY) toward a direction already projected into view
     * space (x/y used for the on-screen direction, z used only to dim the label when the
     * direction points away from the camera), then draws {@code label} past the ray's tip. */
    private void drawDottedRay(GuiGraphics guiGraphics, Vector3f projected, int centerX, int centerY, int radius,
                                int color, String label) {
        float endX = centerX + projected.x() * radius;
        float endY = centerY - projected.y() * radius;

        for (int i = 1; i <= RAY_STEPS; i++) {
            float t = (float) i / RAY_STEPS;
            int px = Math.round(centerX + (endX - centerX) * t);
            int py = Math.round(centerY + (endY - centerY) * t);
            guiGraphics.fill(px - 1, py - 1, px + 2, py + 2, color);
        }

        // View space -Z is forward (away from the camera); +Z is toward the viewer.
        boolean towardsCamera = projected.z() > 0;
        int labelColor = towardsCamera ? color : (color & 0x00FFFFFF) | 0x80000000;
        guiGraphics.drawString(Minecraft.getInstance().font, label,
                Math.round(endX) + 3, Math.round(endY) - 4, labelColor, true);
    }
}
