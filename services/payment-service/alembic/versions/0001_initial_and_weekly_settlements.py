"""0001 initial_and_weekly_settlements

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
    op.execute("""CREATE TABLE IF NOT EXISTS weekly_settlement_batches (
    id SERIAL PRIMARY KEY,
    week_start DATE NOT NULL,
    week_end DATE NOT NULL,
    status VARCHAR(20) NOT NULL DEFAULT 'completed',
    total_payments INTEGER NOT NULL DEFAULT 0,
    total_amount NUMERIC(12, 2) NOT NULL DEFAULT 0,
    gateway_provider VARCHAR(40) NOT NULL DEFAULT 'mock',
    processed_by VARCHAR(50) NOT NULL,
    processed_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);""")
    op.execute("""CREATE TABLE IF NOT EXISTS payments (
    id SERIAL PRIMARY KEY,
    user_id VARCHAR(50) NOT NULL,
    course_id INTEGER NOT NULL,
    lesson_id INTEGER,
    course_title VARCHAR(150) NOT NULL,
    lesson_title VARCHAR(150),
    amount NUMERIC(10, 2) NOT NULL DEFAULT 0,
    currency VARCHAR(10) NOT NULL DEFAULT 'BRL',
    status VARCHAR(20) NOT NULL DEFAULT 'scheduled',
    billing_mode VARCHAR(20) NOT NULL DEFAULT 'weekly_debit',
    provider VARCHAR(50) NOT NULL DEFAULT 'credit_card',
    gateway_provider VARCHAR(40) NOT NULL DEFAULT 'mock',
    gateway_status VARCHAR(30) NOT NULL DEFAULT 'authorized',
    gateway_transaction_id VARCHAR(120),
    card_holder_name VARCHAR(150),
    card_brand VARCHAR(30),
    card_last_four VARCHAR(4),
    external_reference VARCHAR(100),
    scheduled_debit_at TIMESTAMP,
    settled_at TIMESTAMP,
    settlement_batch_id INTEGER REFERENCES weekly_settlement_batches(id),
    paid_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);""")
    op.execute("""CREATE INDEX IF NOT EXISTS idx_payments_user ON payments(user_id);""")
    op.execute("""CREATE INDEX IF NOT EXISTS idx_payments_course ON payments(course_id);""")
    op.execute("""CREATE INDEX IF NOT EXISTS idx_payments_lesson ON payments(lesson_id);""")
    op.execute("""CREATE INDEX IF NOT EXISTS idx_payments_status_scheduled ON payments(status, scheduled_debit_at);""")
    op.execute("""ALTER TABLE payments ADD COLUMN IF NOT EXISTS lesson_id INTEGER;""")
    op.execute("""ALTER TABLE payments ADD COLUMN IF NOT EXISTS lesson_title VARCHAR(150);""")
    op.execute("""ALTER TABLE payments ADD COLUMN IF NOT EXISTS billing_mode VARCHAR(20) NOT NULL DEFAULT 'weekly_debit';""")
    op.execute("""ALTER TABLE payments ADD COLUMN IF NOT EXISTS gateway_provider VARCHAR(40) NOT NULL DEFAULT 'mock';""")
    op.execute("""ALTER TABLE payments ADD COLUMN IF NOT EXISTS gateway_status VARCHAR(30) NOT NULL DEFAULT 'settled';""")
    op.execute("""ALTER TABLE payments ADD COLUMN IF NOT EXISTS gateway_transaction_id VARCHAR(120);""")
    op.execute("""ALTER TABLE payments ADD COLUMN IF NOT EXISTS card_holder_name VARCHAR(150);""")
    op.execute("""ALTER TABLE payments ADD COLUMN IF NOT EXISTS card_brand VARCHAR(30);""")
    op.execute("""ALTER TABLE payments ADD COLUMN IF NOT EXISTS card_last_four VARCHAR(4);""")
    op.execute("""ALTER TABLE payments ADD COLUMN IF NOT EXISTS scheduled_debit_at TIMESTAMP;""")
    op.execute("""ALTER TABLE payments ADD COLUMN IF NOT EXISTS settled_at TIMESTAMP;""")
    op.execute("""ALTER TABLE payments ADD COLUMN IF NOT EXISTS settlement_batch_id INTEGER REFERENCES weekly_settlement_batches(id);""")
    op.execute("""CREATE INDEX IF NOT EXISTS idx_payments_lesson ON payments(lesson_id);""")
    op.execute("""CREATE INDEX IF NOT EXISTS idx_payments_status_scheduled ON payments(status, scheduled_debit_at);""")


def downgrade() -> None:
    pass
