CREATE TABLE IF NOT EXISTS states (
    id SERIAL PRIMARY KEY,
    code CHAR(2) NOT NULL UNIQUE,
    name VARCHAR(100) NOT NULL UNIQUE
);

CREATE TABLE IF NOT EXISTS cities (
    id SERIAL PRIMARY KEY,
    state_id INTEGER NOT NULL REFERENCES states(id) ON DELETE RESTRICT,
    name VARCHAR(100) NOT NULL,
    CONSTRAINT uq_city_state UNIQUE (state_id, name)
);

CREATE INDEX IF NOT EXISTS idx_cities_state_id ON cities(state_id);

CREATE TABLE IF NOT EXISTS students (
    id SERIAL PRIMARY KEY,
    auth_user_id VARCHAR(50) NOT NULL UNIQUE,
    cpf VARCHAR(14) NOT NULL UNIQUE,
    name VARCHAR(150) NOT NULL,
    email VARCHAR(150) NOT NULL UNIQUE,
    whatsapp VARCHAR(30),
    telegram VARCHAR(60),
    state_id INTEGER REFERENCES states(id) ON DELETE RESTRICT,
    city_id INTEGER REFERENCES cities(id) ON DELETE RESTRICT,
    city VARCHAR(100) NOT NULL,
    state VARCHAR(100) NOT NULL,
    education_level VARCHAR(40) NOT NULL DEFAULT 'medio',
    last_activity_at TIMESTAMP,
    last_activity_source VARCHAR(80),
    persistence_expires_at TIMESTAMP,
    persistence_status VARCHAR(20) NOT NULL DEFAULT 'active',
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_students_auth_user_id ON students(auth_user_id);
CREATE INDEX IF NOT EXISTS idx_students_cpf ON students(cpf);
CREATE INDEX IF NOT EXISTS idx_students_state_id ON students(state_id);
CREATE INDEX IF NOT EXISTS idx_students_city_id ON students(city_id);
