package com.ice2974.carpeticeaddition;

import org.junit.jupiter.api.Test;
import org.junit.jupiter.params.ParameterizedTest;
import org.junit.jupiter.params.provider.MethodSource;

import java.util.ArrayList;
import java.util.Collections;
import java.util.List;
import java.util.Set;
import java.util.concurrent.Callable;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.Future;
import java.util.concurrent.TimeUnit;
import java.util.stream.Stream;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.junit.jupiter.api.Assertions.assertTrue;

/**
 * {@link FeatureCompatibilityReporter} 的去重、别名归组、并发安全与异常边界单元测试。
 */
class FeatureCompatibilityReporterTest {
    private record WarnEntry(String featureName, String cause) {
    }

    @Test
    void deduplicatesRepeatedReportsPerFeatureAndIsolatesDistinctFeatures() {
        List<WarnEntry> warnings = Collections.synchronizedList(new ArrayList<>());
        FeatureCompatibilityReporter reporter = new FeatureCompatibilityReporter(
                (featureName, cause) -> warnings.add(new WarnEntry(featureName, cause)));

        RuntimeException firstError = new IllegalStateException("incompatible mixin");
        RuntimeException secondError = new IllegalArgumentException("later failure");
        RuntimeException otherFeatureError = new UnsupportedOperationException("other");

        reporter.report("backpressureCrafter", firstError);
        reporter.report("backpressureCrafter", secondError);
        reporter.report("villagerTradingOptimization", otherFeatureError);
        reporter.report("villagerTradingOptimization", secondError);

        assertEquals(List.of(
                new WarnEntry("backpressureCrafter", firstError.toString()),
                new WarnEntry("villagerTradingOptimization", otherFeatureError.toString())
        ), warnings);
    }

    @Test
    void automaticallyDeduplicatesUnregisteredNewFeatureNames() {
        List<WarnEntry> warnings = Collections.synchronizedList(new ArrayList<>());
        FeatureCompatibilityReporter reporter = new FeatureCompatibilityReporter(
                (featureName, cause) -> warnings.add(new WarnEntry(featureName, cause)));

        RuntimeException failure = new IllegalStateException("new feature hook failed");
        reporter.report("brandNewExperimentalRule", failure);
        reporter.report("brandNewExperimentalRule", new IllegalStateException("repeat 1"));
        reporter.report("renamedFeatureV2", failure);
        reporter.report("renamedFeatureV2", new IllegalStateException("repeat 2"));

        assertEquals(List.of(
                new WarnEntry("brandNewExperimentalRule", failure.toString()),
                new WarnEntry("renamedFeatureV2", failure.toString())
        ), warnings);
    }

    static Stream<List<String>> botTabListAliasOrders() {
        return Stream.of(
                List.of("botTabListName", "botTabListNamePrefix", "botTabListNameSuffix"),
                List.of("botTabListNamePrefix", "botTabListNameSuffix", "botTabListName"),
                List.of("botTabListNameSuffix", "botTabListName", "botTabListNamePrefix")
        );
    }

    @ParameterizedTest
    @MethodSource("botTabListAliasOrders")
    void groupsBotTabListAliasesWhilePreservingFirstReportedFeatureName(List<String> callOrder) {
        List<WarnEntry> warnings = Collections.synchronizedList(new ArrayList<>());
        FeatureCompatibilityReporter reporter = new FeatureCompatibilityReporter(
                (featureName, cause) -> warnings.add(new WarnEntry(featureName, cause)));

        RuntimeException first = new IllegalStateException("tab list error");
        for (int i = 0; i < callOrder.size(); i++) {
            reporter.report(callOrder.get(i), i == 0 ? first : new IllegalStateException("later " + i));
        }

        assertEquals(1, warnings.size(), "同别名组内应只上报一次：" + warnings);
        assertEquals(callOrder.get(0), warnings.get(0).featureName(), "首次日志应保留实际传入的功能名");
        assertEquals(first.toString(), warnings.get(0).cause());
    }

    @Test
    void concurrentReportsForSameFeatureEmitExactlyOnce() throws Exception {
        List<WarnEntry> warnings = Collections.synchronizedList(new ArrayList<>());
        FeatureCompatibilityReporter reporter = new FeatureCompatibilityReporter(
                (featureName, cause) -> warnings.add(new WarnEntry(featureName, cause)));

        int threadCount = 24;
        runConcurrently(threadCount, index -> {
            reporter.report("concurrentFeature", new IllegalStateException("boom-" + index));
            reporter.report("concurrentFeature", new IllegalStateException("boom-repeat-" + index));
        });

        assertEquals(1, warnings.size(), "同一功能高并发竞态下必须严格仅上报一次");
        assertEquals("concurrentFeature", warnings.get(0).featureName());
    }

    @Test
    void concurrentReportsAcrossBotTabListAliasGroupEmitExactlyOnce() throws Exception {
        List<WarnEntry> warnings = Collections.synchronizedList(new ArrayList<>());
        FeatureCompatibilityReporter reporter = new FeatureCompatibilityReporter(
                (featureName, cause) -> warnings.add(new WarnEntry(featureName, cause)));

        List<String> aliases = List.of("botTabListName", "botTabListNamePrefix", "botTabListNameSuffix");
        int threadCount = 24;
        runConcurrently(threadCount, index -> {
            String alias = aliases.get(index % aliases.size());
            reporter.report(alias, new IllegalStateException("tab-race-" + index));
        });

        assertEquals(1, warnings.size(), "同别名组高并发竞态下整个组必须严格仅上报一次");
        assertTrue(Set.copyOf(aliases).contains(warnings.get(0).featureName()),
                "上报功能名应为别名组成员之一：" + warnings.get(0).featureName());
    }

    @Test
    void normalizesNullAndBlankFeatureNamesToSingleUnknownDeduplicationSlot() {
        List<WarnEntry> warnings = Collections.synchronizedList(new ArrayList<>());
        FeatureCompatibilityReporter reporter = new FeatureCompatibilityReporter(
                (featureName, cause) -> warnings.add(new WarnEntry(featureName, cause)));

        RuntimeException first = new IllegalStateException("missing name");
        reporter.report(null, first);
        reporter.report("", new IllegalStateException("empty name"));
        reporter.report("   ", new IllegalStateException("blank name"));

        assertEquals(List.of(new WarnEntry("<unknown>", first.toString())), warnings);
    }

    @Test
    void handlesNullThrowableAndBrokenToStringWithoutThrowing() {
        List<WarnEntry> warnings = Collections.synchronizedList(new ArrayList<>());
        FeatureCompatibilityReporter reporter = new FeatureCompatibilityReporter(
                (featureName, cause) -> warnings.add(new WarnEntry(featureName, cause)));

        Throwable throwingToString = new RuntimeException("ignored") {
            @Override
            public String toString() {
                throw new IllegalStateException("toString exploded");
            }
        };
        Throwable nullToString = new Throwable("ignored") {
            @Override
            public String toString() {
                return null;
            }
        };

        reporter.report("nullThrowableFeature", null);
        reporter.report("brokenToStringFeature", throwingToString);
        reporter.report("nullToStringFeature", nullToString);

        assertEquals(List.of(
                new WarnEntry("nullThrowableFeature", "null"),
                new WarnEntry("brokenToStringFeature", throwingToString.getClass().getName()),
                new WarnEntry("nullToStringFeature", nullToString.getClass().getName())
        ), warnings);
    }

    @Test
    void rejectsNullWarnSink() {
        assertThrows(NullPointerException.class, () -> new FeatureCompatibilityReporter(null));
    }

    @Test
    void staticEntryPointAcceptsRepeatedCallsSafely() {
        FeatureCompatibilityReporter.reportFeatureCompatibilityIssue(
                "FeatureCompatibilityReporterTest.staticSmoke",
                new IllegalStateException("smoke test"));
        FeatureCompatibilityReporter.reportFeatureCompatibilityIssue(
                "FeatureCompatibilityReporterTest.staticSmoke",
                null);
    }

    private interface IndexedTask {
        void run(int index);
    }

    private static void runConcurrently(int threadCount, IndexedTask task) throws Exception {
        ExecutorService executor = Executors.newFixedThreadPool(threadCount);
        CountDownLatch ready = new CountDownLatch(threadCount);
        CountDownLatch start = new CountDownLatch(1);
        List<Callable<Void>> callables = new ArrayList<>(threadCount);
        for (int i = 0; i < threadCount; i++) {
            final int index = i;
            callables.add(() -> {
                ready.countDown();
                if (!start.await(10, TimeUnit.SECONDS)) {
                    throw new AssertionError("Concurrent test threads did not start in time");
                }
                task.run(index);
                return null;
            });
        }
        try {
            List<Future<Void>> futures = new ArrayList<>(threadCount);
            for (Callable<Void> callable : callables) {
                futures.add(executor.submit(callable));
            }
            assertTrue(ready.await(10, TimeUnit.SECONDS), "Worker threads failed to become ready");
            start.countDown();
            for (Future<Void> future : futures) {
                future.get(10, TimeUnit.SECONDS);
            }
        } finally {
            executor.shutdownNow();
        }
    }
}
