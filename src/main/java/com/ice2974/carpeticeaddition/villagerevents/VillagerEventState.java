//#if MC<260000
package com.ice2974.carpeticeaddition.villagerevents;

/** 通过 Mixin 将状态存入转化前的村民实体，避免使用全局转化变量。 */
public interface VillagerEventState {
    void carpetIceAddition$beginDeath(VillagerEventSnapshot snapshot);
    VillagerEventSnapshot carpetIceAddition$deathSnapshot();
    void carpetIceAddition$beginConversion(VillagerEventSnapshot snapshot);
    VillagerEventSnapshot carpetIceAddition$conversionSnapshot();
    boolean carpetIceAddition$conversionActive();
    void carpetIceAddition$recordConversionSpawn(boolean accepted);
    void carpetIceAddition$recordConversionDiscard();
    boolean carpetIceAddition$finishConversion(boolean returnedEntity);
    void carpetIceAddition$abortConversion();
    void carpetIceAddition$clearVillagerEventState();
}
//#endif
