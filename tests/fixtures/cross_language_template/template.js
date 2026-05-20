/** Template service module for parser parity tests. */
const APP_NAME = 'SpecExtractor';

/** Service for user operations. */
class UserService {
  /** Fetch one user by id. */
  fetchById(userId) {
    return { id: userId };
  }
}

/** Normalize raw user input. */
function normalizeInput(raw) {
  return raw.trim().toLowerCase();
}

module.exports = { APP_NAME, UserService, normalizeInput };
