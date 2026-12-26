package com.ice2974.carpeticeaddition.command;

import com.google.gson.Gson;
import com.google.gson.GsonBuilder;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;

import java.io.IOException;
import java.io.Reader;
import java.io.Writer;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.StandardCopyOption;
import java.nio.file.StandardOpenOption;
import java.util.ArrayList;
import java.util.Collection;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.function.Function;

public final class MachineStatusConfigManager {
    private static final Logger LOGGER = LoggerFactory.getLogger(MachineStatusConfigManager.class);
    private static final Gson GSON = new GsonBuilder()
            .disableHtmlEscaping()
            .setPrettyPrinting()
            .create();
    private static final String MOD_DIRECTORY = "carpet-ice-addition";
    private static final String FILE_NAME = "machine_status.json";

    private static Path configPath;
    private static State state = State.DEFAULT;
    private static boolean writeProtected;
    private static long nextRecordId = 1L;
    private static Function<Collection<TrackedMachineRecord>, MachineStatusPositionIndex> indexBuilder =
            MachineStatusPositionIndex::build;

    private MachineStatusConfigManager() {
    }

    static synchronized void setIndexBuilderForTest(
            Function<Collection<TrackedMachineRecord>, MachineStatusPositionIndex> builder
    ) {
        indexBuilder = builder == null ? MachineStatusPositionIndex::build : builder;
    }

    public static synchronized void initialize(Path saveRoot) {
        configPath = resolvePath(saveRoot);
        writeProtected = false;
        State loaded = load(configPath);
        MachineStatusPositionIndex candidateIndex;
        try {
            candidateIndex = indexBuilder.apply(loaded.machines.values());
        } catch (RuntimeException exception) {
            writeProtected = true;
            LOGGER.error(
                    "Failed to build machine status position index for {}. Using defaults with writes disabled until the file is fixed and the server restarted.",
                    configPath,
                    exception
            );
            loaded = State.DEFAULT.copy();
            candidateIndex = MachineStatusPositionIndex.EMPTY;
        }
        state = loaded;
        MachineStatusMonitor.updateIndex(candidateIndex);
    }

    public static synchronized void shutdown() {
        configPath = null;
        state = State.DEFAULT;
        writeProtected = false;
        MachineStatusMonitor.updateIndex(MachineStatusPositionIndex.EMPTY);
    }

    public static synchronized List<MachineRecord> snapshot() {
        ensureInitialized();
        List<MachineRecord> result = new ArrayList<>(state.machines.size());
        for (TrackedMachineRecord tracked : state.machines.values()) {
            result.add(tracked.record());
        }
        return List.copyOf(result);
    }

    public static synchronized MachineRecord getMachine(String name) {
        ensureInitialized();
        TrackedMachineRecord tracked = state.machines.get(name);
        return tracked == null ? null : tracked.record();
    }

    public static synchronized boolean containsMachine(String name) {
        ensureInitialized();
        return state.machines.containsKey(name);
    }

    public static synchronized void addMachine(
            String name,
            String dimension,
            int x,
            int y,
            int z,
            String shutdownBlockState
    ) throws IOException {
        ensureWritable();
        State updated = state.copy();
        updated.machines.put(name, new TrackedMachineRecord(
                nextRecordId++,
                new MachineRecord(name, dimension, x, y, z, shutdownBlockState)
        ));
        commitUpdatedState(updated);
    }

    public static synchronized boolean removeMachine(String name) throws IOException {
        ensureWritable();
        if (!state.machines.containsKey(name)) {
            return false;
        }
        State updated = state.copy();
        updated.machines.remove(name);
        commitUpdatedState(updated);
        return true;
    }

    public static synchronized MachineRecord renameMachine(String name, String newName) throws IOException {
        ensureWritable();
        TrackedMachineRecord existingTracked = state.machines.get(name);
        if (existingTracked == null) {
            return null;
        }
        MachineRecord existing = existingTracked.record();

        State updated = state.copy();
        updated.machines.remove(name);
        MachineRecord renamed = new MachineRecord(newName, existing.dimension(), existing.x(), existing.y(), existing.z(), existing.shutdownBlockState());
        updated.machines.put(newName, new TrackedMachineRecord(nextRecordId++, renamed));
        commitUpdatedState(updated);
        return renamed;
    }

    public static synchronized MachineRecord updateMachineState(String name, String shutdownBlockState) throws IOException {
        ensureWritable();
        TrackedMachineRecord existingTracked = state.machines.get(name);
        if (existingTracked == null) {
            return null;
        }
        MachineRecord existing = existingTracked.record();

        State updated = state.copy();
        MachineRecord replacement = new MachineRecord(
                existing.name(),
                existing.dimension(),
                existing.x(),
                existing.y(),
                existing.z(),
                shutdownBlockState
        );
        updated.machines.put(name, new TrackedMachineRecord(nextRecordId++, replacement));
        commitUpdatedState(updated);
        return replacement;
    }

    public static synchronized MachineRecord moveMachine(
            String name,
            String dimension,
            int x,
            int y,
            int z,
            String shutdownBlockState
    ) throws IOException {
        ensureWritable();
        TrackedMachineRecord existingTracked = state.machines.get(name);
        if (existingTracked == null) {
            return null;
        }
        MachineRecord existing = existingTracked.record();

        State updated = state.copy();
        MachineRecord replacement = new MachineRecord(existing.name(), dimension, x, y, z, shutdownBlockState);
        updated.machines.put(name, new TrackedMachineRecord(nextRecordId++, replacement));
        commitUpdatedState(updated);
        return replacement;
    }

    public static Path resolvePath(Path saveRoot) {
        return saveRoot.resolve(MOD_DIRECTORY).resolve(FILE_NAME);
    }

    private static void commitUpdatedState(State updated) throws IOException {
        // 先于磁盘写入构建候选空间索引：若构建失败则不落盘、不改内存、不改运行时索引。
        MachineStatusPositionIndex candidateIndex;
        try {
            candidateIndex = indexBuilder.apply(updated.machines.values());
        } catch (RuntimeException exception) {
            LOGGER.error("Failed to build candidate machine status position index before saving {}", configPath, exception);
            throw new IOException("Failed to build machine status position index", exception);
        }
        save(updated);
        state = updated;
        MachineStatusMonitor.updateIndex(candidateIndex);
    }

    private static void ensureInitialized() {
        if (configPath == null) {
            throw new IllegalStateException("Machine status config manager has not been initialized");
        }
    }

    private static void ensureWritable() throws IOException {
        ensureInitialized();
        if (writeProtected) {
            LOGGER.warn("Machine status config is write protected after a read failure. Fix the file and restart the server before editing it.");
            throw new IOException("Machine status config is write protected after a read failure");
        }
    }

    private static State load(Path path) {
        if (Files.notExists(path)) {
            return State.DEFAULT.copy();
        }

        try (Reader reader = Files.newBufferedReader(path)) {
            ConfigFileData data = GSON.fromJson(reader, ConfigFileData.class);
            State loaded = State.DEFAULT.copy();
            if (data != null && data.machines != null) {
                for (MachineRecordData recordData : data.machines) {
                    if (recordData == null || recordData.name == null || recordData.name.isBlank()) {
                        continue;
                    }
                    if (loaded.machines.containsKey(recordData.name)) {
                        LOGGER.warn("Duplicate machine status entry '{}' found in {}. Keeping the first one.", recordData.name, path);
                        continue;
                    }
                    loaded.machines.put(recordData.name, new TrackedMachineRecord(
                            nextRecordId++,
                            new MachineRecord(
                                    recordData.name,
                                    recordData.dimension == null ? "" : recordData.dimension,
                                    recordData.x,
                                    recordData.y,
                                    recordData.z,
                                    recordData.shutdownBlockState == null ? "" : recordData.shutdownBlockState
                            )
                    ));
                }
            }
            return loaded;
        } catch (Exception exception) {
            writeProtected = true;
            LOGGER.error("Failed to read machine status config from {}. Using defaults with writes disabled until the file is fixed and the server restarted.", path, exception);
            return State.DEFAULT.copy();
        }
    }

    private static void save(State updatedState) throws IOException {
        if (configPath == null) {
            throw new IOException("Machine status config path has not been initialized");
        }

        try {
            Files.createDirectories(configPath.getParent());
            Path tempFile = configPath.resolveSibling(FILE_NAME + ".tmp");
            try (Writer writer = Files.newBufferedWriter(
                    tempFile,
                    StandardOpenOption.CREATE,
                    StandardOpenOption.TRUNCATE_EXISTING,
                    StandardOpenOption.WRITE
            )) {
                GSON.toJson(new ConfigFileData(updatedState), writer);
            }
            try {
                Files.move(tempFile, configPath, StandardCopyOption.REPLACE_EXISTING, StandardCopyOption.ATOMIC_MOVE);
            } catch (IOException atomicMoveException) {
                Files.move(tempFile, configPath, StandardCopyOption.REPLACE_EXISTING);
            }
        } catch (IOException exception) {
            LOGGER.error("Failed to save machine status config to {}", configPath, exception);
            throw exception;
        }
    }

    public record MachineRecord(String name, String dimension, int x, int y, int z, String shutdownBlockState) {
    }

    public record TrackedMachineRecord(long recordId, MachineRecord record) {
    }

    private static final class State {
        private static final State DEFAULT = new State(new LinkedHashMap<>());

        private final LinkedHashMap<String, TrackedMachineRecord> machines;

        private State(LinkedHashMap<String, TrackedMachineRecord> machines) {
            this.machines = machines;
        }

        private State copy() {
            return new State(new LinkedHashMap<>(this.machines));
        }
    }

    private static final class ConfigFileData {
        private List<MachineRecordData> machines = List.of();

        private ConfigFileData() {
        }

        private ConfigFileData(State state) {
            this.machines = new ArrayList<>(state.machines.size());
            for (TrackedMachineRecord tracked : state.machines.values()) {
                this.machines.add(new MachineRecordData(tracked.record()));
            }
        }
    }

    private static final class MachineRecordData {
        private String name;
        private String dimension;
        private int x;
        private int y;
        private int z;
        private String shutdownBlockState;

        private MachineRecordData() {
        }

        private MachineRecordData(MachineRecord record) {
            this.name = record.name();
            this.dimension = record.dimension();
            this.x = record.x();
            this.y = record.y();
            this.z = record.z();
            this.shutdownBlockState = record.shutdownBlockState();
        }
    }
}
