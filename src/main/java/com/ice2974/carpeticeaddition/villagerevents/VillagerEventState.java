package com.ice2974.carpeticeaddition.villagerevents;

/** 通过 Mixin 将状态存入转化前的村民实体，避免使用全局转化变量。 */
public interface VillagerEventState {
//#if MC<260000
    void carpetIceAddition$beginDeath(VillagerEventSnapshot snapshot);
    VillagerEventSnapshot carpetIceAddition$deathSnapshot();
//#endif
    void carpetIceAddition$beginConversion(VillagerEventSnapshot snapshot);
//#if MC<260000
    VillagerEventSnapshot carpetIceAddition$conversionSnapshot();
//#endif
    boolean carpetIceAddition$conversionActive();
    void carpetIceAddition$recordConversionSpawn(boolean accepted);
    void carpetIceAddition$recordConversionDiscard();
    boolean carpetIceAddition$finishConversion(boolean returnedEntity);
    void carpetIceAddition$abortConversion();
//#if MC>=260000
//$$     boolean carpetIceAddition$convertedDuringDeath();
//#endif
    void carpetIceAddition$clearVillagerEventState();
}
