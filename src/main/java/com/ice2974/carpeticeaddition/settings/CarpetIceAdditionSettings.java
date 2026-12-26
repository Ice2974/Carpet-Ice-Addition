package com.ice2974.carpeticeaddition.settings;

import carpet.api.settings.Rule;
import carpet.api.settings.Validators;
import com.ice2974.carpeticeaddition.rules.CalciteFromDripstoneBlockValidator;
import com.ice2974.carpeticeaddition.rules.CraftableCoralBlocksValidator;
//#if MC>=260400
//$$ import com.ice2974.carpeticeaddition.rules.CraftableIceRecipePack;
//$$ import com.ice2974.carpeticeaddition.rules.StonecuttableSnowBricksRecipePack;
//#endif
import com.ice2974.carpeticeaddition.rules.CustomEndPlatformPositionValidator;
import com.ice2974.carpeticeaddition.rules.FluidTickDelayUtil;
import com.ice2974.carpeticeaddition.rules.FluidTickDelayValidator;

import static carpet.api.settings.RuleCategory.BUGFIX;
import static carpet.api.settings.RuleCategory.CLIENT;
import static carpet.api.settings.RuleCategory.COMMAND;
import static carpet.api.settings.RuleCategory.FEATURE;
import static carpet.api.settings.RuleCategory.OPTIMIZATION;
import static carpet.api.settings.RuleCategory.SURVIVAL;
import static carpet.api.settings.RuleCategory.DISPENSER;

public final class CarpetIceAdditionSettings {
    public static final String ICE = "CarpetIceAddition";
    public static final String BOT = "BOT";

    private CarpetIceAdditionSettings() {
    }

    @Rule(categories = {ICE, FEATURE})
    public static boolean backpressureCrafter = false;

    @Rule(categories = {ICE, FEATURE, SURVIVAL}, validators = CraftableCoralBlocksValidator.class)
    public static boolean craftableCoralBlocks = false;

    @Rule(categories = {ICE, FEATURE, SURVIVAL}, validators = CalciteFromDripstoneBlockValidator.class)
    public static boolean calciteFromDripstoneBlock = false;

    @Rule(
            categories = {ICE, FEATURE},
            options = {"vanilla", "-100,49,0"},
            strict = false,
            validators = CustomEndPlatformPositionValidator.class
    )
    public static String customEndPlatformPosition = "vanilla";

    @Rule(
            categories = {ICE, FEATURE},
            options = {"freeze", "vanilla"},
            strict = false,
            validators = FluidTickDelayValidator.class
    )
    public static String waterFluidTickDelay = FluidTickDelayUtil.VANILLA;

    @Rule(
            categories = {ICE, FEATURE},
            options = {"freeze", "vanilla"},
            strict = false,
            validators = FluidTickDelayValidator.class
    )
    public static String lavaFluidTickDelay = FluidTickDelayUtil.VANILLA;

    @Rule(categories = {ICE, BUGFIX})
    public static boolean recordWorldEventFix = false;

    @Rule(categories = {ICE, FEATURE})
    public static boolean spawnersIgnoreInvisiblePlayers = false;

    @Rule(categories = {ICE, FEATURE})
    public static boolean drownedSpawningInOceanRuins = false;

    @Rule(categories = {ICE, FEATURE})
    public static boolean disableKelpNaturalGrowth = false;

    @Rule(categories = {ICE, FEATURE})
    public static boolean disableNetherPortalDimensionCheck = false;

    @Rule(categories = {ICE, FEATURE, SURVIVAL})
    public static boolean disableFallingBlockDuplicationDimensionCheck = false;

    @Rule(categories = {ICE, FEATURE})
    public static boolean disableAmethystGrowth = false;

    @Rule(categories = {ICE, FEATURE, SURVIVAL})
    public static boolean silkTouchFrostedIce = false;

    @Rule(categories = {ICE, BUGFIX, SURVIVAL, CLIENT})
    public static boolean frostedIceProperToolFix = false;

    @Rule(categories = {ICE, BUGFIX, SURVIVAL, CLIENT})
    public static boolean beaconProperToolFix = false;

    @Rule(categories = {ICE, FEATURE, SURVIVAL})
    public static boolean iceLikeMagmaBlocks = false;

    @Rule(categories = {ICE, FEATURE})
    public static boolean disableNyliumDecay = false;

    @Rule(categories = {ICE, FEATURE})
    public static boolean woolSuppressesSculkSpread = false;

    @Rule(categories = {ICE, FEATURE, SURVIVAL})
    public static boolean meekWarden = false;

    @Rule(categories = {ICE, FEATURE, SURVIVAL, BOT})
    public static boolean fakePlayerIgnoreThornsDamage = false;

    @Rule(categories = {ICE, FEATURE})
    public static boolean itemFrameInvisible = false;

    @Rule(categories = {ICE, FEATURE})
    public static boolean itemFrameFixed = false;

    @Rule(categories = {ICE, FEATURE, SURVIVAL})
    public static boolean easyWaterloggedBlockPlacement = false;

    @Rule(categories = {ICE, FEATURE, SURVIVAL, DISPENSER})
    public static boolean easyCopperOxidation = false;

    @Rule(categories = {ICE, FEATURE, SURVIVAL})
    public static boolean portableInfiniteWater = false;

    @Rule(categories = {ICE, FEATURE, SURVIVAL, CLIENT})
    public static boolean disableAirborneMiningPenalty = false;

    @Rule(categories = {ICE, FEATURE, CLIENT})
    public static boolean disableIllegalTextCharacterCheck = false;

    @Rule(categories = {ICE, FEATURE})
    public static boolean disablePlayerAttackingTamedMobs = false;

    @Rule(categories = {ICE, FEATURE})
    public static boolean enhancedTrident = false;

    @Rule(categories = {ICE, SURVIVAL})
    public static boolean phantomSpawnWarning = false;

    @Rule(
            categories = {ICE, COMMAND},
            options = {"false", "true", "ops", "0", "1", "2", "3", "4"},
            validators = Validators.CommandLevel.class
    )
    public static String commandKillItem = "ops";

    @Rule(
            categories = {ICE, COMMAND},
            options = {"false", "true", "ops", "0", "1", "2", "3", "4"},
            validators = Validators.CommandLevel.class
    )
    public static String commandMachineStatus = "ops";

    @Rule(
            categories = {ICE, COMMAND},
            options = {"false", "true", "ops", "0", "1", "2", "3", "4"},
            validators = Validators.CommandLevel.class
    )
    public static String commandNetherPortalCreationController = "ops";

    @Rule(
            categories = {ICE, COMMAND},
            options = {"false", "true", "ops", "0", "1", "2", "3", "4"},
            validators = Validators.CommandLevel.class
    )
    public static String commandWeakload = "ops";

    @Rule(categories = {ICE})
    public static boolean machineStatusRollbackWarning = false;

    @Rule(
            categories = {ICE, BOT},
            options = {"#none", "[Bot]"},
            strict = false
    )
    public static String botTabListNamePrefix = "#none";

    @Rule(
            categories = {ICE, BOT},
            options = {"#none", "[Fake]"},
            strict = false
    )
    public static String botTabListNameSuffix = "#none";

    @Rule(categories = {ICE, FEATURE, CLIENT})
    public static boolean beaconIgnoresObstruction = false;

    @Rule(categories = {ICE, FEATURE})
    public static boolean namedWanderingTraderPersistence = false;

    @Rule(categories = {ICE, FEATURE, OPTIMIZATION})
    public static boolean villagerTradingOptimization = false;

    @Rule(categories = {ICE, FEATURE, OPTIMIZATION})
    public static boolean ironGolemSpawningOptimization = false;

    @Rule(categories = {ICE, BUGFIX, SURVIVAL})
    public static boolean nameTagDuplicateNamingFix = false;

    @Rule(categories = {ICE, FEATURE, SURVIVAL})
    public static boolean enchantedGoldenAppleEffectRollback = false;

    @Rule(categories = {ICE, FEATURE})
    public static boolean bedrockImpalingPort = false;

    @Rule(categories = {ICE, FEATURE})
    public static boolean betterTridentDespawnCondition = false;

    @Rule(categories = {ICE, FEATURE, SURVIVAL})
    public static boolean ironGolemDropsRawIron = false;

    @Rule(categories = {ICE, FEATURE, SURVIVAL})
    public static boolean voidDamageTriggersTotem = false;

    @Rule(
            categories = {ICE, FEATURE},
            options = {"false", "true", "useOnly", "fallOnly"}
    )
    public static String toughAnvil = "false";

    public static boolean preventsAnvilUseDamage() {
        return "true".equals(toughAnvil) || "useOnly".equals(toughAnvil);
    }

    public static boolean preventsAnvilFallDamage() {
        return "true".equals(toughAnvil) || "fallOnly".equals(toughAnvil);
    }

    @Rule(categories = {ICE, FEATURE, SURVIVAL})
    public static boolean tuffFromBubbleColumns = false;

    @Rule(categories = {ICE, FEATURE, SURVIVAL})
    public static boolean sonicBoomDropsEchoShards = false;

    @Rule(categories = {ICE})
    public static boolean carpetIceAdditionEasterEgg = true;

//#if MC<12103
//$$     @Rule(categories = {ICE, BUGFIX, CLIENT})
//$$     public static boolean carpetSingleplayerExitCrashFix = true;
//$$
//$$     @Rule(categories = {ICE, BUGFIX})
//$$     public static boolean ctrlQStonecuttingFix = false;
//#endif

//#if MC>=12111
    @Rule(categories = {ICE, FEATURE})
    public static boolean mobsSpawnWithoutSpears = false;
//#endif

//#if MC>=260200
//$$     @Rule(categories = {ICE, FEATURE, SURVIVAL})
//$$     public static boolean cinnabarFromGeysers = false;
//#endif

//#if MC>=260400
//$$     @Rule(categories = {ICE, FEATURE, SURVIVAL}, validators = CraftableIceRecipePack.ConflictValidator.class)
//$$     public static boolean craftableIce = false;
//$$
//$$     @Rule(categories = {ICE, FEATURE, SURVIVAL}, validators = StonecuttableSnowBricksRecipePack.ConflictValidator.class)
//$$     public static boolean stonecuttableSnowBricks = false;
//#endif
}
