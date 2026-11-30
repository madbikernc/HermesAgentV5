// Version: 1.0.0
//
// 1.0.0 (2026-11-29): initial version. Purely a @Mod entry point -- the client-only GUI overlay
// registration lives in the Dist.CLIENT-gated ClientEvents nested class so nothing HUD-related
// ever loads on a dedicated server. All rendering logic lives in AxisHudOverlay.
package com.muncraft.axishud;

import net.neoforged.api.distmarker.Dist;
import net.neoforged.fml.common.EventBusSubscriber;
import net.neoforged.fml.common.Mod;
import net.neoforged.neoforge.client.gui.VanillaGuiLayers;
import net.neoforged.neoforge.client.event.RegisterGuiLayersEvent;
import net.neoforged.bus.api.SubscribeEvent;

@Mod(AxisHudMod.MODID)
public class AxisHudMod {

    public static final String MODID = "axishud";

    public AxisHudMod() {
    }

    @EventBusSubscriber(modid = MODID, bus = EventBusSubscriber.Bus.MOD, value = Dist.CLIENT)
    public static class ClientEvents {

        @SubscribeEvent
        public static void onRegisterGuiLayers(RegisterGuiLayersEvent event) {
            event.registerAboveAll(net.minecraft.resources.ResourceLocation.fromNamespaceAndPath(MODID, "axis_hud"),
                    new AxisHudOverlay());
        }
    }
}
