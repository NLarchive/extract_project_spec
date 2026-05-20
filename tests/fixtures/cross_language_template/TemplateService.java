package fixtures.template;

/** Template service module for parser parity tests. */
public class TemplateService {
    public static final String APP_NAME = "SpecExtractor";

    /** Service for user operations. */
    static class UserService {
        /** Fetch one user by id. */
        public int fetchById(int userId) {
            return userId;
        }
    }

    /** Normalize raw user input. */
    public static String normalizeInput(String raw) {
        return raw.trim().toLowerCase();
    }
}
