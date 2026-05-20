package fixtures.template

/** Template service module for parser parity tests. */
const val APP_NAME = "SpecExtractor"

/** Service for user operations. */
class UserService {
    /** Fetch one user by id. */
    fun fetchById(userId: Int): Map<String, Int> {
        return mapOf("id" to userId)
    }
}

/** Normalize raw user input. */
fun normalizeInput(raw: String): String {
    return raw.trim().lowercase()
}
