import com.microsoft.sqlserver.jdbc.SQLServerAccessTokenCallback;
import com.microsoft.sqlserver.jdbc.SqlAuthenticationToken;

public final class HdaaProbeTokenCallback implements SQLServerAccessTokenCallback {
    private static volatile String token;
    private static volatile long expiresAt;

    public static synchronized void configure(String value, long expiry) {
        if (value == null || value.isEmpty() || expiry <= System.currentTimeMillis()) {
            throw new IllegalArgumentException("A valid runtime token is required.");
        }
        token = value;
        expiresAt = expiry;
    }

    public static synchronized void clear() {
        token = null;
        expiresAt = 0;
    }

    @Override
    public synchronized SqlAuthenticationToken getAccessToken(String spn, String stsurl) {
        if (token == null || expiresAt <= System.currentTimeMillis() + 30000) {
            throw new IllegalStateException("Refresh the runtime token before connecting.");
        }
        return new SqlAuthenticationToken(token, expiresAt);
    }
}
