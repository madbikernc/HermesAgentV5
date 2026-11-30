// Version: 1.0.0
//
// 1.0.0 (2026-11-29): initial version. Registers the /closest command on the server command
// dispatcher; all actual logic lives in ClosestCommand.
package com.muncraft.closestfinder;

import net.neoforged.bus.api.SubscribeEvent;
import net.neoforged.fml.common.Mod;
import net.neoforged.neoforge.common.NeoForge;
import net.neoforged.neoforge.event.RegisterCommandsEvent;

@Mod(ClosestFinderMod.MODID)
public class ClosestFinderMod {

    public static final String MODID = "closestfinder";

    public ClosestFinderMod() {
        NeoForge.EVENT_BUS.register(this);
    }

    @SubscribeEvent
    public void onRegisterCommands(RegisterCommandsEvent event) {
        ClosestCommand.register(event.getDispatcher());
    }
}
