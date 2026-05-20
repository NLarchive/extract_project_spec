<?php
/** Template service module for parser parity tests. */
const APP_NAME = 'SpecExtractor';

/** Service for user operations. */
class UserService {
    /** Fetch one user by id. */
    public function fetchById(int $userId): array {
        return ['id' => $userId];
    }
}

/** Normalize raw user input. */
function normalizeInput(string $raw): string {
    return strtolower(trim($raw));
}
