//#if MC<260000
package com.ice2974.carpeticeaddition.command;

import com.ice2974.carpeticeaddition.CarpetIceAdditionMod;
import com.ice2974.carpeticeaddition.translation.TranslationFormatUtil;
import net.minecraft.ChatFormatting;
import net.minecraft.network.chat.Component;
import net.minecraft.network.chat.Style;

import java.util.Locale;
import java.lang.reflect.Constructor;
import java.lang.reflect.Field;
import java.lang.reflect.Method;
import java.lang.reflect.Modifier;
import java.util.concurrent.atomic.AtomicBoolean;
import java.util.function.Function;

/** 用于兼容 1.21.x 运行时聊天事件构造和方法名差异。 */
final class KillItemLegacyTextEvents {
    private KillItemLegacyTextEvents() {
    }

    static Style commandButtonStyle(String command) {
        Style style = Style.EMPTY.withColor(ChatFormatting.AQUA);
        style = withClickEvent(style, command);
        return withHoverEvent(style);
    }

    // ClickEvent 与 HoverEvent 的反射解析结果各自独立缓存、独立失败标志，
    // 一个事件构造失败不会全局禁用另一个事件。解析得到的不可变 EventBindings
    // 一次性缓存 event class / action class / action 常量 / event 构造器 / Style setter，
    // 之后每次按钮生成只执行 newInstance + Method.invoke，不再重复任何反射查找。
    // 懒加载用 synchronized 双检锁，保证要么发布完整可用的 bindings，要么保持 null；
    // 不会出现半初始化状态。
    private static volatile EventBindings<String> clickBindings;
    private static volatile EventBindings<Component> hoverBindings;
    private static final AtomicBoolean CLICK_EVENT_FAILED = new AtomicBoolean(false);
    private static final AtomicBoolean HOVER_EVENT_FAILED = new AtomicBoolean(false);

    private static Style withClickEvent(Style style, String command) {
        if (CLICK_EVENT_FAILED.get()) {
            return style;
        }
        EventBindings<String> bindings = clickBindings;
        if (bindings == null) {
            try {
                bindings = loadClickBindings();
            } catch (Throwable throwable) {
                CLICK_EVENT_FAILED.set(true);
                reportTextEventFailure("killitemTextEvents", throwable);
                return style;
            }
        }
        try {
            Object clickEvent = bindings.eventFactory.apply(command);
            return (Style) bindings.styleSetter.invoke(style, clickEvent);
        } catch (Throwable throwable) {
            CLICK_EVENT_FAILED.set(true);
            reportTextEventFailure("killitemTextEvents", throwable);
        }
        return style;
    }

    private static Style withHoverEvent(Style style) {
        if (HOVER_EVENT_FAILED.get()) {
            return style;
        }
        EventBindings<Component> bindings = hoverBindings;
        if (bindings == null) {
            try {
                bindings = loadHoverBindings();
            } catch (Throwable throwable) {
                HOVER_EVENT_FAILED.set(true);
                reportTextEventFailure("killitemTextEvents", throwable);
                return style;
            }
        }
        try {
            Object hoverEvent = bindings.eventFactory.apply(Component.literal(TranslationFormatUtil.translate("command.carpet-ice-addition.killitem.button.hover")));
            return (Style) bindings.styleSetter.invoke(style, hoverEvent);
        } catch (Throwable throwable) {
            HOVER_EVENT_FAILED.set(true);
            reportTextEventFailure("killitemTextEvents", throwable);
        }
        return style;
    }

    private static void reportTextEventFailure(String featureName, Throwable throwable) {
        // 委托给项目既有的 feature-level 兼容性上报机制，首次失败 warn 一次，后续静默 fallback。
        CarpetIceAdditionMod.reportFeatureCompatibilityIssue(featureName, throwable);
    }

    // 不可变：解析完成后所有字段不再变化，可安全发布给其它线程。
    private static final class EventBindings<A> {
        final Method styleSetter;
        final Function<A, Object> eventFactory;

        EventBindings(Method styleSetter, Function<A, Object> eventFactory) {
            this.styleSetter = styleSetter;
            this.eventFactory = eventFactory;
        }
    }

    private static EventBindings<String> loadClickBindings() throws ReflectiveOperationException {
        EventBindings<String> existing = clickBindings;
        if (existing != null) {
            return existing;
        }
        synchronized (KillItemCommand.class) {
            if (clickBindings == null) {
                clickBindings = resolveClickBindings();
            }
            return clickBindings;
        }
    }

    private static EventBindings<Component> loadHoverBindings() throws ReflectiveOperationException {
        EventBindings<Component> existing = hoverBindings;
        if (existing != null) {
            return existing;
        }
        synchronized (KillItemCommand.class) {
            if (hoverBindings == null) {
                hoverBindings = resolveHoverBindings();
            }
            return hoverBindings;
        }
    }

    // 一次性解析 ClickEvent 全部反射元数据：event class、action class、action 常量、
    // event 构造器、Style setter。解析期复用既有反射原语，解析结果全部缓存进 EventBindings。
    private static EventBindings<String> resolveClickBindings() throws ReflectiveOperationException {
        Class<?> clickEventClass = findStyleEventType("RUN_COMMAND");
        Class<?> actionClass = requireActionClass(clickEventClass, "RUN_COMMAND");
        Object actionConstant = actionConstant(actionClass, "RUN_COMMAND");
        Constructor<?> constructor;
        if (clickEventClass.isInterface()) {
            constructor = findInterfaceEventConstructor(clickEventClass, actionClass, "RUN_COMMAND", String.class);
        } else {
            constructor = clickEventClass.getConstructor(actionClass, String.class);
        }
        Method styleSetter = findStyleSetter(clickEventClass);
        Function<String, Object> factory = command -> {
            try {
                if (clickEventClass.isInterface()) {
                    return constructor.newInstance(command);
                }
                return constructor.newInstance(actionConstant, command);
            } catch (ReflectiveOperationException e) {
                throw new RuntimeException(e);
            }
        };
        return new EventBindings<>(styleSetter, factory);
    }

    // 一次性解析 HoverEvent 全部反射元数据，结构与 resolveClickBindings 对称。
    private static EventBindings<Component> resolveHoverBindings() throws ReflectiveOperationException {
        Class<?> hoverEventClass = findStyleEventType("SHOW_TEXT");
        Class<?> actionClass = requireActionClass(hoverEventClass, "SHOW_TEXT");
        Object actionConstant = actionConstant(actionClass, "SHOW_TEXT");
        Constructor<?> constructor;
        if (hoverEventClass.isInterface()) {
            constructor = findInterfaceEventConstructor(hoverEventClass, actionClass, "SHOW_TEXT", Component.class);
        } else {
            constructor = findLegacyHoverConstructor(hoverEventClass, actionClass);
        }
        Method styleSetter = findStyleSetter(hoverEventClass);
        Function<Component, Object> factory = text -> {
            try {
                if (hoverEventClass.isInterface()) {
                    return constructor.newInstance(text);
                }
                return constructor.newInstance(actionConstant, text);
            } catch (ReflectiveOperationException e) {
                throw new RuntimeException(e);
            }
        };
        return new EventBindings<>(styleSetter, factory);
    }

    // 接口形态（1.21.5+）：在嵌套实现类中找到形如 (paramType) 的构造器，
    // 并用 hasAction 验证其产出的事件 action 正确。仅解析期调用一次。
    private static Constructor<?> findInterfaceEventConstructor(Class<?> eventClass, Class<?> actionClass,
                                                                String actionName, Class<?> paramType) throws ReflectiveOperationException {
        for (Class<?> eventImplClass : eventClass.getDeclaredClasses()) {
            if (eventClass.isAssignableFrom(eventImplClass)) {
                try {
                    Constructor<?> constructor = eventImplClass.getDeclaredConstructor(paramType);
                    Object sample = constructor.newInstance(paramType == String.class ? "" : Component.empty());
                    if (hasAction(sample, eventClass, actionClass, actionName)) {
                        return constructor;
                    }
                } catch (NoSuchMethodException ignored) {
                    // 尝试下一个嵌套的事件实现。
                }
            }
        }
        throw new NoSuchMethodException("No " + actionName + " event implementation");
    }

    // 旧式 class 形态 HoverEvent：在公有构造器中匹配 (actionClass, Text)。
    private static Constructor<?> findLegacyHoverConstructor(Class<?> hoverEventClass, Class<?> actionClass) throws NoSuchMethodException {
        for (Constructor<?> constructor : hoverEventClass.getConstructors()) {
            Class<?>[] parameterTypes = constructor.getParameterTypes();
            if (parameterTypes.length == 2
                    && parameterTypes[0] == actionClass
                    && parameterTypes[1].isAssignableFrom(Component.class)) {
                return constructor;
            }
        }
        throw new NoSuchMethodException("No legacy show text hover event constructor");
    }

    // 在 Style 上找到接受 eventClass 的 setter（返回 Style、单参、参数可赋值）。
    private static Method findStyleSetter(Class<?> eventClass) throws NoSuchMethodException {
        for (Method method : Style.class.getMethods()) {
            Class<?>[] parameterTypes = method.getParameterTypes();
            if (method.getReturnType() == Style.class
                    && parameterTypes.length == 1
                    && parameterTypes[0].isAssignableFrom(eventClass)) {
                return method;
            }
        }
        throw new NoSuchMethodException("No style event setter for " + eventClass.getName());
    }

    private static Class<?> findStyleEventType(String actionName) throws NoSuchMethodException {
        for (Field field : Style.class.getDeclaredFields()) {
            Class<?> fieldType = field.getType();
            if (findActionClass(fieldType, actionName) != null) {
                return fieldType;
            }
        }
        throw new NoSuchMethodException("No style event type for action " + actionName);
    }

    @SuppressWarnings({"unchecked", "rawtypes"})
    private static Object actionConstant(Class<?> actionClass, String actionName) throws ReflectiveOperationException {
        // 新式（1.21.5+）Action 为 enum，常量名不被运行期映射重写，可直接按名取。
        if (actionClass.isEnum()) {
            return Enum.valueOf((Class<Enum>) actionClass.asSubclass(Enum.class), actionName);
        }
        // 旧式（1.21.1-1.21.4）HoverEvent$Action 为普通类，常量字段名在运行期
        // intermediary 映射下被改写为 field_XXXX，不能按名查找；改为遍历静态常量
        // 并按其序列化名（值内 String 实例字段，如 "show_text"）匹配，与字段映射命名无关。
        Object constant = findPlainActionConstant(actionClass, actionName);
        if (constant == null) {
            throw new NoSuchFieldException("No action constant " + actionName + " on " + actionClass.getName());
        }
        return constant;
    }

    // 普通类形态 Action 常量查找：运行期字段名被 intermediary 重映射，不能按名取字段；
    // 改为遍历该 Action 类自身的 public static final 字段，读取常量值后比较其序列化名。
    // actionName 为开发期名称（如 "SHOW_TEXT"），序列化名为其小写形式（如 "show_text"）。
    private static Object findPlainActionConstant(Class<?> actionClass, String actionName) {
        String serialized = actionName.toLowerCase(Locale.ROOT);
        try {
            for (Field field : actionClass.getDeclaredFields()) {
                int modifiers = field.getModifiers();
                if (!Modifier.isStatic(modifiers) || !Modifier.isFinal(modifiers)) {
                    continue;
                }
                if (!actionClass.isAssignableFrom(field.getType())) {
                    continue;
                }
                field.setAccessible(true);
                Object value = field.get(null);
                if (value != null && serialized.equals(readActionSerializedName(value))) {
                    return value;
                }
            }
        } catch (ReflectiveOperationException ignored) {
            // 字段访问失败则视为该常量未找到，继续尝试其它字段。
        }
        return null;
    }

    // 读取 Action 常量的序列化名（如 "show_text"），不依赖字段/方法名（运行期会被重映射）。
    // HoverEvent$Action 实现了 StringIdentifiable，序列化名存储在唯一的 String 实例字段中。
    private static String readActionSerializedName(Object action) throws ReflectiveOperationException {
        for (Field field : action.getClass().getDeclaredFields()) {
            if (Modifier.isStatic(field.getModifiers()) || field.getType() != String.class) {
                continue;
            }
            field.setAccessible(true);
            Object value = field.get(action);
            if (value instanceof String s) {
                return s;
            }
        }
        return null;
    }

    private static boolean hasAction(Object event, Class<?> eventClass, Class<?> actionClass, String actionName) throws ReflectiveOperationException {
        for (Method method : eventClass.getMethods()) {
            if (method.getParameterCount() == 0 && method.getReturnType() == actionClass) {
                Object action = method.invoke(event);
                return action instanceof Enum<?> actionEnum && actionEnum.name().equals(actionName);
            }
        }
        return false;
    }

    private static Class<?> requireActionClass(Class<?> eventClass, String actionName) throws NoSuchMethodException {
        Class<?> actionClass = findActionClass(eventClass, actionName);
        if (actionClass == null) {
            throw new NoSuchMethodException("No action " + actionName + " on " + eventClass.getName());
        }
        return actionClass;
    }

    private static Class<?> findActionClass(Class<?> eventClass, String actionName) {
        // 1) enum 形态（1.21.5+ ClickEvent/HoverEvent Action 与 1.21.1-1.21.4 ClickEvent$Action）：
        // 遍历嵌套枚举类的常量，按 enum 常量名匹配（enum 名不被运行期映射重写）。
        for (Class<?> nestedClass : eventClass.getDeclaredClasses()) {
            if (nestedClass.isEnum()) {
                for (Object constant : nestedClass.getEnumConstants()) {
                    if (constant instanceof Enum<?> action && action.name().equals(actionName)) {
                        return nestedClass;
                    }
                }
            }
        }
        // 2) 普通类形态（1.21.1-1.21.4 HoverEvent$Action）：运行期字段名被 intermediary
        // 重映射为 field_XXXX，不能按名查找字段；改为遍历嵌套类的静态 final 字段，
        // 读取常量值的序列化名（如 "show_text"）匹配。返回该嵌套类作为 actionClass。
        String serialized = actionName.toLowerCase(Locale.ROOT);
        for (Class<?> nestedClass : eventClass.getDeclaredClasses()) {
            if (nestedClass.isEnum()) {
                continue;
            }
            if (hasPlainActionConstant(nestedClass, serialized)) {
                return nestedClass;
            }
        }
        return null;
    }

    // 普通类形态 Action 是否含序列化名匹配的静态 final 常量。运行期字段名不可用，
    // 故按字段值的序列化名匹配；字段类型必须为该 Action 类自身或其超类/接口。
    private static boolean hasPlainActionConstant(Class<?> actionClass, String serialized) {
        try {
            for (Field field : actionClass.getDeclaredFields()) {
                int modifiers = field.getModifiers();
                if (!Modifier.isStatic(modifiers) || !Modifier.isFinal(modifiers)) {
                    continue;
                }
                if (!actionClass.isAssignableFrom(field.getType())) {
                    continue;
                }
                field.setAccessible(true);
                Object value = field.get(null);
                if (value != null && serialized.equals(readActionSerializedName(value))) {
                    return true;
                }
            }
        } catch (ReflectiveOperationException ignored) {
            // 字段访问失败则视为该类无匹配常量。
        }
        return false;
    }

}
//#endif
