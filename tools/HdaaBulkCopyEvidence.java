import java.util.ArrayList;
import java.util.List;
import java.util.logging.Handler;
import java.util.logging.Level;
import java.util.logging.LogRecord;
import java.util.logging.Logger;

public final class HdaaBulkCopyEvidence extends Handler {
    private static final Logger LOGGER = Logger.getLogger("com.microsoft.sqlserver.jdbc");
    private static HdaaBulkCopyEvidence active;
    private final Level previousLevel;
    private final boolean previousParents;
    private int entries;
    private int completions;
    private int fallbacks;
    private final List<String> exceptions = new ArrayList<>();

    private HdaaBulkCopyEvidence() {
        previousLevel = LOGGER.getLevel();
        previousParents = LOGGER.getUseParentHandlers();
        setLevel(Level.FINER);
        LOGGER.setLevel(Level.FINER);
        LOGGER.setUseParentHandlers(false);
        LOGGER.addHandler(this);
    }

    public static synchronized void begin() {
        if (active != null) {
            throw new IllegalStateException("Bulk-copy instrumentation is already active.");
        }
        active = new HdaaBulkCopyEvidence();
    }

    public static synchronized int[] end() {
        if (active == null) {
            throw new IllegalStateException("Bulk-copy instrumentation was not started.");
        }
        HdaaBulkCopyEvidence handler = active;
        LOGGER.removeHandler(handler);
        LOGGER.setLevel(handler.previousLevel);
        LOGGER.setUseParentHandlers(handler.previousParents);
        active = null;
        return new int[] {handler.entries, handler.completions, handler.fallbacks};
    }

    public static synchronized String[] exceptions() {
        if (active == null) {
            throw new IllegalStateException("Bulk-copy instrumentation was not started.");
        }
        return active.exceptions.toArray(new String[0]);
    }

    @Override
    public synchronized void publish(LogRecord record) {
        String message = record.getMessage();
        if ("com.microsoft.sqlserver.jdbc.SQLServerBulkCopy".equals(record.getSourceClassName())
                && "writeToServer".equals(record.getSourceMethodName())) {
            if (message != null && ("ENTRY".equals(message) || message.startsWith("ENTRY "))) {
                entries++;
            } else if (message != null && ("RETURN".equals(message) || message.startsWith("RETURN "))) {
                completions++;
            }
        }
        if (message != null && message.contains("Falling back to the original implementation")) {
            fallbacks++;
        }
        if ("com.microsoft.sqlserver.jdbc.internals.SQLServerException".equals(record.getLoggerName())
                && message != null && message.startsWith("*** SQLException:")) {
            if (exceptions.size() == 8) {
                exceptions.remove(0);
            }
            String diagnostic = message
                    .replaceAll("eyJ[A-Za-z0-9_-]+\\.[A-Za-z0-9_-]+\\.[A-Za-z0-9_-]+", "[REDACTED]")
                    .replaceAll("jdbc:sqlserver://\\S+", "[REDACTED JDBC URL]");
            exceptions.add(diagnostic.substring(0, Math.min(1500, diagnostic.length())));
        }
        // Never retain log parameters or general driver traces.
    }

    @Override
    public void flush() {}

    @Override
    public void close() {}
}
