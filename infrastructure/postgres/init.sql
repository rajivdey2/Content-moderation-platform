-- Initialize database and user

-- Create database if it doesn't exist
SELECT 'CREATE DATABASE content_moderation'
WHERE NOT EXISTS (SELECT FROM pg_database WHERE datname = 'content_moderation')\gexec

-- Grant privileges
GRANT ALL PRIVILEGES ON DATABASE content_moderation TO moderation_user;