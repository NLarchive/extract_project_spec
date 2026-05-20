/** Template service module for parser parity tests. */
export const APP_NAME = 'SpecExtractor';

/** Service for user operations. */
export class UserService {
  /** Fetch one user by id. */
  fetchById(userId: number): { id: number } {
    return { id: userId };
  }
}

/** Normalize raw user input. */
export function normalizeInput(raw: string): string {
  return raw.trim().toLowerCase();
}
