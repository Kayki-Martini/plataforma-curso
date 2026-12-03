"""0001 initial_auth_schema

Revision ID: 0001_initial
Revises: 
Create Date: 2026-12-01 00:00:00
"""
from alembic import op

revision = "0001_initial"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""CREATE TABLE IF NOT EXISTS users (
    id SERIAL PRIMARY KEY,
    name VARCHAR(150) NOT NULL,
    email VARCHAR(150) NOT NULL UNIQUE,
    hashed_password VARCHAR(255) NOT NULL,
    role VARCHAR(20) NOT NULL DEFAULT 'aluno',
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);""")
    op.execute("""CREATE INDEX IF NOT EXISTS idx_auth_users_email ON users(email);""")


def downgrade() -> None:
    pass
