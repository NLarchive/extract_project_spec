-- Template service schema for parser parity tests
CREATE TABLE user_service (
  id INT PRIMARY KEY,
  raw_input VARCHAR(255)
);

-- Fetch one user by id
CREATE VIEW user_service_view AS
SELECT id, raw_input
FROM user_service;
