package com.ice2974.carpeticeaddition;

import org.slf4j.Logger;
import org.slf4j.LoggerFactory;

import java.util.Map;
import java.util.Objects;
import java.util.Set;
import java.util.concurrent.ConcurrentHashMap;

/**
 * 功能兼容性问题的去重上报（每类问题仅首个实例上报，避免刷屏）。
 * Logger 名与入口类 MOD_NAME 保持一致。
 */
public final class FeatureCompatibilityReporter {
    private static final Logger LOGGER = LoggerFactory.getLogger("Carpet Ice Addition");
    private static final String UNKNOWN_FEATURE_NAME = "<unknown>";
    private static final String WARN_TEMPLATE =
            "[Carpet Ice Addition] Compatibility issue in feature {}. Feature will be safely skipped. Cause: {}";

    // botTabListNamePrefix / botTabListNameSuffix 与 botTabListName 共用同一功能域的去重状态。
    private static final Map<String, String> FEATURE_ALIASES = Map.of(
            "botTabListNamePrefix", "botTabListName",
            "botTabListNameSuffix", "botTabListName"
    );

    private static final FeatureCompatibilityReporter DEFAULT = new FeatureCompatibilityReporter(
            (featureName, cause) -> LOGGER.warn(WARN_TEMPLATE, featureName, cause)
    );

    @FunctionalInterface
    interface WarnSink {
        void warn(String featureName, String cause);
    }

    private final Set<String> reportedFeatures = ConcurrentHashMap.newKeySet();
    private final WarnSink warnSink;

    FeatureCompatibilityReporter(WarnSink warnSink) {
        this.warnSink = Objects.requireNonNull(warnSink, "warnSink");
    }

    /**
     * 上报功能兼容性异常；同一功能（或同别名组）在进程生命周期内仅首次触发时输出 warn。
     */
    public static void reportFeatureCompatibilityIssue(String featureName, Throwable throwable) {
        DEFAULT.report(featureName, throwable);
    }

    void report(String featureName, Throwable throwable) {
        String displayFeatureName = normalizeDisplayName(featureName);
        String canonicalKey = canonicalFeatureKey(displayFeatureName);
        // 高频调用路径先做无锁读过滤，命中后避免进入 putIfAbsent 桶锁竞争。
        if (reportedFeatures.contains(canonicalKey)) {
            return;
        }
        if (reportedFeatures.add(canonicalKey)) {
            warnSink.warn(displayFeatureName, describeCause(throwable));
        }
    }

    private static String normalizeDisplayName(String featureName) {
        if (featureName == null || featureName.isBlank()) {
            return UNKNOWN_FEATURE_NAME;
        }
        return featureName;
    }

    private static String canonicalFeatureKey(String normalizedFeatureName) {
        return FEATURE_ALIASES.getOrDefault(normalizedFeatureName, normalizedFeatureName);
    }

    private static String describeCause(Throwable throwable) {
        if (throwable == null) {
            return "null";
        }
        try {
            String description = throwable.toString();
            return description != null ? description : throwable.getClass().getName();
        } catch (Throwable ignored) {
            return throwable.getClass().getName();
        }
    }
}
