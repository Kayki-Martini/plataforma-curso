"""0001 initial_and_enade_exam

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
    op.execute("""CREATE TABLE IF NOT EXISTS lessons (
    id SERIAL PRIMARY KEY,
    course_id INTEGER NOT NULL,
    title VARCHAR(150) NOT NULL,
    description TEXT NOT NULL,
    type VARCHAR(20) NOT NULL,
    order_index INTEGER NOT NULL,
    release_week INTEGER NOT NULL,
    duration_minutes INTEGER NOT NULL,
    price NUMERIC(10, 2) NOT NULL DEFAULT 0,
    content TEXT,
    cards_json TEXT NOT NULL DEFAULT '[]',
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT uq_course_order UNIQUE (course_id, order_index)
);""")
    op.execute("""CREATE INDEX IF NOT EXISTS idx_lessons_course ON lessons(course_id);""")
    op.execute("""CREATE TABLE IF NOT EXISTS enade_exams (
    id SERIAL PRIMARY KEY,
    lesson_id INTEGER NOT NULL UNIQUE REFERENCES lessons(id) ON DELETE CASCADE,
    title VARCHAR(180) NOT NULL,
    instructions TEXT,
    total_questions INTEGER NOT NULL DEFAULT 30 CHECK (total_questions = 30),
    passing_score NUMERIC(5, 2) NOT NULL DEFAULT 60.00 CHECK (passing_score > 0 AND passing_score <= 100),
    max_attempts INTEGER NOT NULL DEFAULT 3 CHECK (max_attempts >= 1),
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);""")
    op.execute("""CREATE TABLE IF NOT EXISTS enade_questions (
    id SERIAL PRIMARY KEY,
    exam_id INTEGER NOT NULL REFERENCES enade_exams(id) ON DELETE CASCADE,
    question_number INTEGER NOT NULL CHECK (question_number BETWEEN 1 AND 30),
    competency_area VARCHAR(60) NOT NULL DEFAULT 'componente_especifico',
    context_text TEXT,
    statement TEXT NOT NULL,
    option_a TEXT NOT NULL,
    option_b TEXT NOT NULL,
    option_c TEXT NOT NULL,
    option_d TEXT NOT NULL,
    option_e TEXT NOT NULL,
    correct_option CHAR(1) NOT NULL CHECK (correct_option IN ('A', 'B', 'C', 'D', 'E')),
    explanation TEXT,
    CONSTRAINT uq_exam_question_number UNIQUE (exam_id, question_number)
);""")
    op.execute("""CREATE TABLE IF NOT EXISTS enade_attempts (
    id SERIAL PRIMARY KEY,
    exam_id INTEGER NOT NULL REFERENCES enade_exams(id) ON DELETE CASCADE,
    lesson_id INTEGER NOT NULL,
    user_id VARCHAR(50) NOT NULL,
    attempt_number INTEGER NOT NULL,
    answers_json TEXT NOT NULL,
    correct_count INTEGER NOT NULL,
    total_questions INTEGER NOT NULL DEFAULT 30,
    score NUMERIC(5, 2) NOT NULL,
    passed BOOLEAN NOT NULL DEFAULT FALSE,
    submitted_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);""")
    op.execute("""CREATE INDEX IF NOT EXISTS idx_enade_questions_exam ON enade_questions(exam_id);""")
    op.execute("""CREATE INDEX IF NOT EXISTS idx_enade_attempts_user_lesson ON enade_attempts(user_id, lesson_id);""")
    op.execute("""ALTER TABLE lessons ADD COLUMN IF NOT EXISTS cards_json TEXT NOT NULL DEFAULT '[]';""")
    op.execute("""ALTER TABLE lessons ADD COLUMN IF NOT EXISTS price NUMERIC(10, 2) NOT NULL DEFAULT 0;""")


def downgrade() -> None:
    pass
