<?php

/**
 * Service that fetches user records.
 */
final class UserService
{
    /**
     * Fetch a user by identifier.
     */
    public function fetchById(int $id): array
    {
        return ["id" => $id];
    }
}

function helper_format(string $value): string
{
    return trim($value);
}

const APP_ENV = "test";
