package com.ice2974.carpeticeaddition.command;

import com.google.gson.Gson;
import com.google.gson.GsonBuilder;
import com.google.gson.JsonElement;
import com.google.gson.JsonIOException;
import com.google.gson.JsonObject;
import com.google.gson.JsonSyntaxException;
import com.google.gson.stream.JsonReader;
import com.google.gson.stream.JsonToken;
import net.fabricmc.loader.api.FabricLoader;
import net.minecraft.resources.Identifier;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;

import java.io.IOException;
import java.io.Reader;
import java.io.StringReader;
import java.io.StringWriter;
import java.io.Writer;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.LinkOption;
import java.nio.file.Path;
import java.nio.file.StandardCopyOption;
import java.nio.file.StandardOpenOption;
import java.util.Collections;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Objects;
import java.util.Set;

/**
 * 管理 /netherPortalCreationController 的全局配置持久化与无锁只读快照。
 * 配置文件位于 &lt;实例目录&gt;/config/carpet-ice-addition/nether_portal_creation_controller.json。
 */
public final class NetherPortalCreationControllerConfigManager {
    private static final Logger LOGGER = LoggerFactory.getLogger(NetherPortalCreationControllerConfigManager.class);
    private static final Gson GSON = new GsonBuilder()
            .disableHtmlEscaping()
            .setPrettyPrinting()
            .create();
    private static final String DEFAULT_NAMESPACE = "minecraft";
    private static final String MOD_DIRECTORY = "carpet-ice-addition";
    private static final String FILE_NAME = "nether_portal_creation_controller.json";

    private static Path configPath;
    private static State state = State.DEFAULT;
    private static boolean writeProtected;
    private static volatile Snapshot currentSnapshot = Snapshot.DEFAULT;
    private static TempFileWriterOpener tempFileWriterOpener = NetherPortalCreationControllerConfigManager::openTempFileWriter;

    private NetherPortalCreationControllerConfigManager() {
    }

    public static synchronized void initialize() {
        initialize(FabricLoader.getInstance().getConfigDir());
    }

    public static synchronized void initialize(Path configDir) {
        configPath = resolvePath(Objects.requireNonNull(configDir, "configDir"));
        tempFileWriterOpener = NetherPortalCreationControllerConfigManager::openTempFileWriter;
        writeProtected = false;
        state = load(configPath);
        currentSnapshot = state.toSnapshot();
    }

    public static synchronized void shutdown() {
        configPath = null;
        tempFileWriterOpener = NetherPortalCreationControllerConfigManager::openTempFileWriter;
        state = State.DEFAULT;
        writeProtected = false;
        currentSnapshot = Snapshot.DEFAULT;
    }

    static synchronized void setTempFileWriterOpenerForTest(TempFileWriterOpener writerOpener) {
        tempFileWriterOpener = Objects.requireNonNull(writerOpener, "writerOpener");
    }

    /**
     * 无锁读取当前配置快照；未初始化或已关闭时安全回退到 vanilla 默认快照。
     */
    public static Snapshot snapshot() {
        return currentSnapshot;
    }

    public static synchronized boolean isWriteProtected() {
        return writeProtected;
    }

    public static boolean containsEntity(ListType listType, String entityId) {
        String normalized = tryNormalizeEntityId(entityId);
        if (normalized == null) {
            return false;
        }
        return currentSnapshot.list(listType).contains(normalized);
    }

    public static Set<String> listValues(ListType listType) {
        return currentSnapshot.list(listType);
    }

    public static synchronized boolean setMode(Mode mode) throws IOException {
        Objects.requireNonNull(mode, "mode");
        ensureWritable();
        if (state.mode == mode) {
            return false;
        }
        State updated = state.copy();
        updated.mode = mode;
        save(updated);
        applyState(updated);
        return true;
    }

    public static synchronized boolean addEntity(ListType listType, String entityId) throws IOException {
        Objects.requireNonNull(listType, "listType");
        ensureWritable();
        String normalized = requireValidEntityId(entityId);
        State updated = state.copy();
        boolean changed = updated.list(listType).add(normalized);
        if (!changed) {
            return false;
        }
        save(updated);
        applyState(updated);
        return true;
    }

    public static synchronized boolean removeEntity(ListType listType, String entityId) throws IOException {
        Objects.requireNonNull(listType, "listType");
        ensureWritable();
        String normalized = requireValidEntityId(entityId);
        State updated = state.copy();
        boolean changed = updated.list(listType).remove(normalized);
        if (!changed) {
            return false;
        }
        save(updated);
        applyState(updated);
        return true;
    }

    public static synchronized boolean clearList(ListType listType) throws IOException {
        Objects.requireNonNull(listType, "listType");
        ensureWritable();
        if (state.list(listType).isEmpty()) {
            return false;
        }
        State updated = state.copy();
        updated.list(listType).clear();
        save(updated);
        applyState(updated);
        return true;
    }

    public static Path resolvePath(Path configDir) {
        return configDir.resolve(MOD_DIRECTORY).resolve(FILE_NAME);
    }

    public static String tryNormalizeEntityId(String entityId) {
        if (entityId == null) {
            return null;
        }
        String normalized = entityId.trim();
        if (normalized.isEmpty()) {
            return null;
        }
        if (normalized.indexOf(':') < 0) {
            normalized = DEFAULT_NAMESPACE + ":" + normalized;
        }
        Identifier identifier = Identifier.tryParse(normalized);
        if (identifier == null || identifier.getNamespace().isEmpty() || identifier.getPath().isEmpty()) {
            return null;
        }
        return identifier.toString();
    }

    private static String requireValidEntityId(String entityId) {
        String normalized = tryNormalizeEntityId(entityId);
        if (normalized == null) {
            throw new IllegalArgumentException("Invalid entity identifier: " + entityId);
        }
        return normalized;
    }

    private static void applyState(State updated) {
        state = updated;
        currentSnapshot = updated.toSnapshot();
    }

    private static void ensureInitialized() {
        if (configPath == null) {
            throw new IllegalStateException("Nether portal creation controller config manager has not been initialized");
        }
    }

    private static void ensureWritable() throws IOException {
        ensureInitialized();
        if (writeProtected) {
            LOGGER.warn("Nether portal creation controller config is write protected after a read failure. Fix the file and restart the server before editing it.");
            throw new WriteProtectedException("Nether portal creation controller config is write protected after a read failure");
        }
    }

    @SuppressWarnings("deprecation") // 使用 setLenient(false) 以兼容 1.21.1–26.4 全部随包 Gson 版本（旧版本无 Strictness）。
    private static State load(Path path) {
        if (Files.notExists(path)) {
            return State.DEFAULT.copy();
        }

        try {
            String rawContent = readUtf8Strictly(path);
            // Gson 2.10.1 的 setLenient(false) 与 2.11+ 的 LEGACY_STRICT 仍允许字符串字面量内含裸控制字符，先按 RFC 8259 预检。
            validateNoUnescapedControlCharactersInStrings(rawContent);
            try (JsonReader jsonReader = new JsonReader(new StringReader(rawContent))) {
                // 显式关闭宽松解析，确保未加引号键名、单引号或尾随垃圾内容会触发损坏写保护。
                jsonReader.setLenient(false);
                if (jsonReader.peek() == JsonToken.END_DOCUMENT) {
                    throw new JsonSyntaxException("Config file is empty");
                }
                JsonElement root = GSON.getAdapter(JsonElement.class).read(jsonReader);
                if (jsonReader.peek() != JsonToken.END_DOCUMENT) {
                    throw new JsonSyntaxException("Unexpected trailing JSON content");
                }
                if (root == null || !root.isJsonObject()) {
                    throw new JsonSyntaxException("Config root must be a JSON object");
                }

                JsonObject object = root.getAsJsonObject();
                Mode loadedMode = Mode.VANILLA;
                if (object.has("mode")) {
                    JsonElement modeElement = object.get("mode");
                    if (!modeElement.isJsonPrimitive() || !modeElement.getAsJsonPrimitive().isString()) {
                        throw new IllegalArgumentException("Field 'mode' must be a string");
                    }
                    loadedMode = Mode.fromConfigValue(modeElement.getAsString());
                }

                State loaded = new State(loadedMode, new LinkedHashSet<>(), new LinkedHashSet<>());
                readEntityList(object, "whitelist", loaded.whitelist, path);
                readEntityList(object, "blacklist", loaded.blacklist, path);
                return loaded;
            }
        } catch (Exception exception) {
            writeProtected = true;
            LOGGER.error(
                    "Failed to read nether portal creation controller config from {}. Using vanilla defaults with writes disabled until the file is fixed and the server restarted.",
                    path,
                    exception
            );
            return State.DEFAULT.copy();
        }
    }

    private static String readUtf8Strictly(Path path) throws IOException {
        try (Reader reader = Files.newBufferedReader(path, StandardCharsets.UTF_8)) {
            StringWriter writer = new StringWriter();
            reader.transferTo(writer);
            return writer.toString();
        }
    }

    private static void validateNoUnescapedControlCharactersInStrings(String json) {
        boolean inString = false;
        boolean escaped = false;
        for (int i = 0; i < json.length(); i++) {
            char ch = json.charAt(i);
            if (!inString) {
                if (ch == '"') {
                    inString = true;
                }
                continue;
            }
            if (ch < 0x20) {
                throw new JsonSyntaxException("Unescaped control character in JSON string literal");
            }
            if (escaped) {
                escaped = false;
            } else if (ch == '\\') {
                escaped = true;
            } else if (ch == '"') {
                inString = false;
            }
        }
    }

    private static void readEntityList(JsonObject object, String fieldName, Set<String> target, Path path) {
        if (!object.has(fieldName) || object.get(fieldName).isJsonNull()) {
            return;
        }
        JsonElement listElement = object.get(fieldName);
        if (!listElement.isJsonArray()) {
            throw new JsonSyntaxException("Field '" + fieldName + "' must be a JSON array");
        }
        for (JsonElement element : listElement.getAsJsonArray()) {
            if (!element.isJsonPrimitive() || !element.getAsJsonPrimitive().isString()) {
                throw new JsonSyntaxException("Entries in '" + fieldName + "' must be strings");
            }
            String raw = element.getAsString();
            String normalized = tryNormalizeEntityId(raw);
            if (normalized == null) {
                LOGGER.warn("Skipping invalid entity identifier '{}' in '{}' from {}", raw, fieldName, path);
                continue;
            }
            target.add(normalized);
        }
    }

    private static Writer openTempFileWriter(Path tempFile) throws IOException {
        return Files.newBufferedWriter(
                tempFile,
                StandardCharsets.UTF_8,
                StandardOpenOption.CREATE,
                StandardOpenOption.TRUNCATE_EXISTING,
                StandardOpenOption.WRITE
        );
    }

    private static void save(State updatedState) throws IOException {
        if (configPath == null) {
            throw new IOException("Nether portal creation controller config path has not been initialized");
        }

        Path tempFile = configPath.resolveSibling(FILE_NAME + ".tmp");
        boolean tempFileOpened = false;
        try {
            Files.createDirectories(configPath.getParent());
            try (Writer writer = tempFileWriterOpener.open(tempFile)) {
                tempFileOpened = true;
                GSON.toJson(new ConfigFileData(updatedState), writer);
            } catch (JsonIOException exception) {
                // Gson 会将写出阶段的 IOException 包装为运行时异常 JsonIOException，此处统一转为 IOException。
                throw new IOException("Failed to serialize nether portal creation controller config", exception);
            }
            try {
                Files.move(tempFile, configPath, StandardCopyOption.REPLACE_EXISTING, StandardCopyOption.ATOMIC_MOVE);
            } catch (IOException atomicMoveException) {
                Files.move(tempFile, configPath, StandardCopyOption.REPLACE_EXISTING);
            }
        } catch (IOException exception) {
            if (tempFileOpened) {
                deleteTempFileQuietly(tempFile, exception);
            }
            LOGGER.error("Failed to save nether portal creation controller config to {}", configPath, exception);
            throw exception;
        }
    }

    private static void deleteTempFileQuietly(Path tempFile, IOException primaryException) {
        try {
            if (Files.isRegularFile(tempFile, LinkOption.NOFOLLOW_LINKS)) {
                Files.deleteIfExists(tempFile);
            }
        } catch (IOException cleanupException) {
            primaryException.addSuppressed(cleanupException);
            LOGGER.warn("Failed to clean up temporary config file {}", tempFile, cleanupException);
        }
    }

    @FunctionalInterface
    interface TempFileWriterOpener {
        Writer open(Path tempFile) throws IOException;
    }

    public enum Mode {
        VANILLA("vanilla"),
        WHITELIST("whitelist"),
        BLACKLIST("blacklist");

        private final String id;

        Mode(String id) {
            this.id = id;
        }

        public String id() {
            return this.id;
        }

        public static Mode fromConfigValue(String value) {
            if (value == null) {
                throw new IllegalArgumentException("Mode cannot be null");
            }
            return switch (value) {
                case "vanilla" -> VANILLA;
                case "whitelist" -> WHITELIST;
                case "blacklist" -> BLACKLIST;
                default -> throw new IllegalArgumentException("Unknown mode: " + value);
            };
        }
    }

    public enum ListType {
        WHITELIST,
        BLACKLIST
    }

    public static final class WriteProtectedException extends IOException {
        public WriteProtectedException(String message) {
            super(message);
        }
    }

    public record Snapshot(Mode mode, Set<String> whitelist, Set<String> blacklist) {
        public static final Snapshot DEFAULT = new Snapshot(Mode.VANILLA, Set.of(), Set.of());

        public Snapshot {
            Objects.requireNonNull(mode, "mode");
            whitelist = Collections.unmodifiableSet(new LinkedHashSet<>(whitelist));
            blacklist = Collections.unmodifiableSet(new LinkedHashSet<>(blacklist));
        }

        public Set<String> list(ListType listType) {
            return switch (listType) {
                case WHITELIST -> this.whitelist;
                case BLACKLIST -> this.blacklist;
            };
        }

        /**
         * 判定归一化后的实体类型 ID 是否允许在目标维度创建下界传送门。
         */
        public boolean allowsNormalizedEntityId(String normalizedEntityId) {
            return switch (this.mode) {
                case VANILLA -> true;
                case WHITELIST -> !this.whitelist.isEmpty() && this.whitelist.contains(normalizedEntityId);
                case BLACKLIST -> this.blacklist.isEmpty() || !this.blacklist.contains(normalizedEntityId);
            };
        }

        /**
         * 判定实体类型 ID（支持省略 minecraft: 前缀）是否允许在目标维度创建下界传送门。
         */
        public boolean allowsEntityId(String entityId) {
            if (this.mode == Mode.VANILLA) {
                return true;
            }
            if (this.mode == Mode.WHITELIST && this.whitelist.isEmpty()) {
                return false;
            }
            if (this.mode == Mode.BLACKLIST && this.blacklist.isEmpty()) {
                return true;
            }
            String normalized = tryNormalizeEntityId(entityId);
            if (normalized == null) {
                return this.mode == Mode.BLACKLIST;
            }
            return allowsNormalizedEntityId(normalized);
        }
    }

    private static final class State {
        private static final State DEFAULT = new State(Mode.VANILLA, new LinkedHashSet<>(), new LinkedHashSet<>());

        private Mode mode;
        private final LinkedHashSet<String> whitelist;
        private final LinkedHashSet<String> blacklist;

        private State(Mode mode, LinkedHashSet<String> whitelist, LinkedHashSet<String> blacklist) {
            this.mode = mode;
            this.whitelist = whitelist;
            this.blacklist = blacklist;
        }

        private LinkedHashSet<String> list(ListType listType) {
            return switch (listType) {
                case WHITELIST -> this.whitelist;
                case BLACKLIST -> this.blacklist;
            };
        }

        private State copy() {
            return new State(this.mode, new LinkedHashSet<>(this.whitelist), new LinkedHashSet<>(this.blacklist));
        }

        private Snapshot toSnapshot() {
            return new Snapshot(this.mode, this.whitelist, this.blacklist);
        }
    }

    private static final class ConfigFileData {
        private String mode;
        private List<String> whitelist = List.of();
        private List<String> blacklist = List.of();

        private ConfigFileData() {
        }

        private ConfigFileData(State state) {
            this.mode = state.mode.id();
            this.whitelist = List.copyOf(state.whitelist);
            this.blacklist = List.copyOf(state.blacklist);
        }
    }
}
