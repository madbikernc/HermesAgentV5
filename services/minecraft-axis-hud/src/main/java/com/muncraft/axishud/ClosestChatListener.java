// Version: 1.0.0
//
// 1.0.0 (2026-11-29): initial version. Feeds every incoming system chat message (command
// feedback, not player chat) to ClosestResultTracker; it decides whether the text matches.
package com.muncraft.axishud;

import net.neoforged.api.distmarker.Dist;
import net.neoforged.bus.api.SubscribeEvent;
import net.neoforged.fml.common.EventBusSubscriber;
import net.neoforged.neoforge.client.event.ClientChatReceivedEvent;

@EventBusSubscriber(modid = AxisHudMod.MODID, bus = EventBusSubscriber.Bus.GAME, value = Dist.CLIENT)
public final class ClosestChatListener {

    private ClosestChatListener() {
    }

    @SubscribeEvent
    public static void onSystemChat(ClientChatReceivedEvent.System event) {
        ClosestResultTracker.onSystemMessage(event.getMessage().getString());
    }
}
