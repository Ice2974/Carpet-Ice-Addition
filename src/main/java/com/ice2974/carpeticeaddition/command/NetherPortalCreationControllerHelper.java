package com.ice2974.carpeticeaddition.command;

import com.ice2974.carpeticeaddition.command.NetherPortalCreationControllerConfigManager.Mode;
import com.ice2974.carpeticeaddition.command.NetherPortalCreationControllerConfigManager.Snapshot;
import net.minecraft.core.registries.BuiltInRegistries;
import net.minecraft.world.entity.Entity;

/**
 * 为跨版本下界传送门创建控制 Mixin 提供统一的无锁热路径判定辅助。
 */
public final class NetherPortalCreationControllerHelper {
    private NetherPortalCreationControllerHelper() {
    }

    public static boolean canCreatePortal(Entity entity) {
        if (entity == null) {
            return true;
        }
        Snapshot snapshot = NetherPortalCreationControllerConfigManager.snapshot();
        Mode mode = snapshot.mode();
        if (mode == Mode.VANILLA) {
            return true;
        }
        if (mode == Mode.WHITELIST && snapshot.whitelist().isEmpty()) {
            return false;
        }
        if (mode == Mode.BLACKLIST && snapshot.blacklist().isEmpty()) {
            return true;
        }
        String entityId = BuiltInRegistries.ENTITY_TYPE.getKey(entity.getType()).toString();
        return snapshot.allowsNormalizedEntityId(entityId);
    }
}
