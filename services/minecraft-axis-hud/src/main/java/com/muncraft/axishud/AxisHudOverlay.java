// Version: 1.0.0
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

    private static final int TEXT_X = 6;
    private static final int TEXT_Y = 6;
    private static final int LINE_HEIGHT = 10;

    private static final int GIZMO_CENTER_X = 40;
    private static final int GIZMO_CENTER_Y = TEXT_Y + 3 * LINE_HEIGHT + 34;
    private static final int GIZMO_RADIUS = 28;
    private static final int GIZMO_STEPS = 12;

    @Override
    public void render(GuiGraphics guiGraphics, DeltaTracker deltaTracker) {
        Minecraft mc = Minecraft.getInstance();
        Player player = mc.player;
        if (player == null || mc.level == null || mc.options.hideGui) {
            return;
        }

        Vec3 pos = player.getPosition(deltaTracker.getGameTimeDeltaPartialTick(true));
        drawCoordinates(guiGraphics, mc.font, pos);
        drawGizmo(guiGraphics, mc);
    }

    private void drawCoordinates(GuiGraphics guiGraphics, Font font, Vec3 pos) {
        guiGraphics.drawString(font, Component.literal(String.format("X: %.2f", pos.x)),
                TEXT_X, TEXT_Y, COLOR_X, true);
        guiGraphics.drawString(font, Component.literal(String.format("Y: %.2f", pos.y)),
                TEXT_X, TEXT_Y + LINE_HEIGHT, COLOR_Y, true);
        guiGraphics.drawString(font, Component.literal(String.format("Z: %.2f", pos.z)),
                TEXT_X, TEXT_Y + 2 * LINE_HEIGHT, COLOR_Z, true);
    }

    private void drawGizmo(GuiGraphics guiGraphics, Minecraft mc) {
        Quaternionf viewRotation = new Quaternionf(mc.gameRenderer.getMainCamera().rotation()).conjugate();

        drawAxis(guiGraphics, viewRotation, new Vector3f(1, 0, 0), COLOR_X, "X");
        drawAxis(guiGraphics, viewRotation, new Vector3f(0, 1, 0), COLOR_Y, "Y");
        drawAxis(guiGraphics, viewRotation, new Vector3f(0, 0, 1), COLOR_Z, "Z");

        guiGraphics.fill(GIZMO_CENTER_X - 1, GIZMO_CENTER_Y - 1, GIZMO_CENTER_X + 2, GIZMO_CENTER_Y + 2,
                0xFFFFFFFF);
    }

    private void drawAxis(GuiGraphics guiGraphics, Quaternionf viewRotation, Vector3f worldAxis, int color,
                           String label) {
        Vector3f projected = viewRotation.transform(new Vector3f(worldAxis));

        float endX = GIZMO_CENTER_X + projected.x() * GIZMO_RADIUS;
        float endY = GIZMO_CENTER_Y - projected.y() * GIZMO_RADIUS;

        for (int i = 1; i <= GIZMO_STEPS; i++) {
            float t = (float) i / GIZMO_STEPS;
            int px = Math.round(GIZMO_CENTER_X + (endX - GIZMO_CENTER_X) * t);
            int py = Math.round(GIZMO_CENTER_Y + (endY - GIZMO_CENTER_Y) * t);
            guiGraphics.fill(px - 1, py - 1, px + 2, py + 2, color);
        }

        // View space -Z is forward (away from the camera); +Z is toward the viewer.
        boolean towardsCamera = projected.z() > 0;
        int labelColor = towardsCamera ? color : (color & 0x00FFFFFF) | 0x80000000;
        guiGraphics.drawString(Minecraft.getInstance().font, label,
                Math.round(endX) + 3, Math.round(endY) - 4, labelColor, true);
    }
}
