-- Canonical users table
CREATE TABLE analytics.users (
    id INT PRIMARY KEY,
    email VARCHAR(255)
);

-- Active users view
CREATE VIEW active_users AS
SELECT id, email FROM analytics.users;
