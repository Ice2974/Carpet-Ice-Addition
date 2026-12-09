package com.ice2974.carpeticeaddition.villagerevents;

import carpet.logging.Logger;
import carpet.logging.LoggerRegistry;
import net.minecraft.network.chat.Component;

public final class VillagerEventsLogger {
    public static boolean __villagerEvents;
    private static final String[] OPTIONS = {"all", "death", "zombified", "witch"};
    private static Logger logger;

    private VillagerEventsLogger() { }

    public static void register() {
        try {
            logger = new Logger(VillagerEventsLogger.class.getField("__villagerEvents"), "villagerEvents", "all", OPTIONS, true);
            LoggerRegistry.registerLogger("villagerEvents", logger);
        } catch (ReflectiveOperationException exception) {
//#if MC<260000
            throw new IllegalStateException("Unable to register villagerEvents logger", exception);
//#else
//$$             throw new IllegalStateException(exception);
//#endif
        }
    }

    public static boolean active() { return __villagerEvents && logger != null; }

    public static void send(String event, Component message) {
        if (!active()) return;
        logger.log(option -> ("all".equals(option) || event.equals(option)) ? new Component[]{message} : null);
    }
}
