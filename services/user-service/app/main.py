import calendar
import logging
import os
import re
import unicodedata
from datetime import datetime

from fastapi import Depends, FastAPI, HTTPException, Query, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jose import JWTError, jwt
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator
from sqlalchemy import Column, DateTime, ForeignKey, Integer, String, UniqueConstraint, create_engine, func, or_, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, declarative_base, relationship, sessionmaker


logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s - %(message)s",
)
logger = logging.getLogger("user-service")

DATABASE_URL = os.getenv("DATABASE_URL", "postgresql://user_user:user_pass@localhost:5432/user_db")
JWT_SECRET = os.getenv("JWT_SECRET", "super-secret-jwt-key")
JWT_ALGORITHM = os.getenv("JWT_ALGORITHM", "HS256")

engine = create_engine(DATABASE_URL, pool_pre_ping=True)
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)
Base = declarative_base()
security = HTTPBearer()

app = FastAPI(title="user-service", version="2.0.0", description="Gestao de alunos com normalizacao de cidades e estados.")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

PERSISTENCE_POLICY_MONTHS = 6
PERSISTENCE_STATUS_ACTIVE = "active"
PERSISTENCE_STATUS_EXPIRED = "expired"

BRAZILIAN_STATES: list[tuple[str, str, list[str]]] = [
    ("AC", "Acre", ["Rio Branco", "Cruzeiro do Sul"]),
    ("AL", "Alagoas", ["Maceio", "Arapiraca"]),
    ("AP", "Amapa", ["Macapa", "Santana"]),
    ("AM", "Amazonas", ["Manaus", "Parintins"]),
    ("BA", "Bahia", ["Salvador", "Feira de Santana", "Vitoria da Conquista"]),
    ("CE", "Ceara", ["Fortaleza", "Caucaia", "Juazeiro do Norte"]),
    ("DF", "Distrito Federal", ["Brasilia"]),
    ("ES", "Espirito Santo", ["Vitoria", "Vila Velha", "Serra"]),
    ("GO", "Goias", ["Goiania", "Aparecida de Goiania", "Anapolis"]),
    ("MA", "Maranhao", ["Sao Luis", "Imperatriz"]),
    ("MT", "Mato Grosso", ["Cuiaba", "Varzea Grande", "Rondonopolis"]),
    ("MS", "Mato Grosso do Sul", ["Campo Grande", "Dourados"]),
    ("MG", "Minas Gerais", ["Belo Horizonte", "Uberlandia", "Contagem", "Juiz de Fora"]),
    ("PA", "Para", ["Belem", "Ananindeua", "Santarem"]),
    ("PB", "Paraiba", ["Joao Pessoa", "Campina Grande"]),
    ("PR", "Parana", ["Curitiba", "Londrina", "Maringa", "Ponta Grossa"]),
    ("PE", "Pernambuco", ["Recife", "Jaboatao dos Guararapes", "Olinda", "Caruaru"]),
    ("PI", "Piaui", ["Teresina", "Parnaiba"]),
    ("RJ", "Rio de Janeiro", ["Rio de Janeiro", "Niteroi", "Duque de Caxias", "Nova Iguacu"]),
    ("RN", "Rio Grande do Norte", ["Natal", "Mossoro"]),
    ("RS", "Rio Grande do Sul", ["Porto Alegre", "Canoas", "Caxias do Sul", "Pelotas", "Santa Maria", "Sapucaia do Sul", "Novo Hamburgo"]),
    ("RO", "Rondonia", ["Porto Velho", "Ji-Parana"]),
    ("RR", "Roraima", ["Boa Vista"]),
    ("SC", "Santa Catarina", ["Florianopolis", "Joinville", "Blumenau", "Chapeco"]),
    ("SP", "Sao Paulo", ["Sao Paulo", "Campinas", "Guarulhos", "Santos", "Ribeirao Preto", "Sorocaba"]),
    ("SE", "Sergipe", ["Aracaju", "Nossa Senhora do Socorro"]),
    ("TO", "Tocantins", ["Palmas", "Araguaina"]),
]


class State(Base):
    __tablename__ = "states"

    id = Column(Integer, primary_key=True, index=True)
    code = Column(String(2), unique=True, nullable=False, index=True)
    name = Column(String(100), unique=True, nullable=False)
    cities = relationship("City", back_populates="state", cascade="all, delete-orphan")


class City(Base):
    __tablename__ = "cities"
    __table_args__ = (UniqueConstraint("state_id", "name", name="uq_city_state"),)

    id = Column(Integer, primary_key=True, index=True)
    state_id = Column(Integer, ForeignKey("states.id"), nullable=False, index=True)
    name = Column(String(100), nullable=False)
    state = relationship("State", back_populates="cities")


class Student(Base):
    __tablename__ = "students"

    id = Column(Integer, primary_key=True, index=True)
    auth_user_id = Column(String(50), unique=True, nullable=False, index=True)
    cpf = Column(String(14), unique=True, nullable=False, index=True)
    name = Column(String(150), nullable=False)
    email = Column(String(150), unique=True, nullable=False)
    whatsapp = Column(String(30), nullable=True)
    telegram = Column(String(60), nullable=True)
    state_id = Column(Integer, ForeignKey("states.id"), nullable=True, index=True)
    city_id = Column(Integer, ForeignKey("cities.id"), nullable=True, index=True)
    city = Column(String(100), nullable=False)
    state = Column(String(100), nullable=False)
    education_level = Column(String(40), nullable=False, default="medio")
    last_activity_at = Column(DateTime, nullable=True)
    last_activity_source = Column(String(80), nullable=True)
    persistence_expires_at = Column(DateTime, nullable=True)
    persistence_status = Column(String(20), nullable=False, default=PERSISTENCE_STATUS_ACTIVE)
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)
    updated_at = Column(DateTime, nullable=False, default=datetime.utcnow, onupdate=datetime.utcnow)

    state_ref = relationship("State")
    city_ref = relationship("City")


class StateResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    code: str
    name: str


class CityCreate(BaseModel):
    state_id: int | None = Field(default=None, gt=0)
    state_code: str | None = Field(default=None, min_length=2, max_length=2)
    name: str = Field(min_length=2, max_length=100)


class CityResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    state_id: int
    state_code: str
    state_name: str
    name: str


def normalize_cpf(value: str) -> str:
    # Aceita CPF com ou sem mascara; preserva zeros iniciais.
    if not re.fullmatch(r"(?:[0-9]{11}|[0-9]{3}\.[0-9]{3}\.[0-9]{3}-[0-9]{2})", value.strip()):
        raise ValueError("CPF deve conter 11 digitos, com ou sem mascara.")
    return re.sub(r"[.-]", "", value.strip())


def normalize_email(value: str) -> str:
    value = value.strip().lower()
    if not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", value):
        raise ValueError("E-mail invalido.")
    return value


def location_key(value: str) -> str:
    return " ".join("".join(c for c in unicodedata.normalize("NFKD", value.casefold()) if not unicodedata.combining(c)).split())


class StudentBase(BaseModel):
    auth_user_id: str = Field(min_length=1, max_length=50)
    cpf: str = Field(min_length=11, max_length=14)
    name: str = Field(min_length=3, max_length=150)
    email: str = Field(min_length=5, max_length=150)
    whatsapp: str | None = Field(default=None, max_length=30)
    telegram: str | None = Field(default=None, max_length=60)
    state_id: int | None = Field(default=None, gt=0)
    city_id: int | None = Field(default=None, gt=0)
    city: str | None = Field(default=None, min_length=2, max_length=100)
    state: str | None = Field(default=None, min_length=2, max_length=100)
    education_level: str = Field(default="medio", min_length=2, max_length=40)

    @field_validator("cpf")
    @classmethod
    def validate_cpf(cls, value):
        return normalize_cpf(value)

    @field_validator("email")
    @classmethod
    def validate_email(cls, value):
        return normalize_email(value)

    @model_validator(mode="after")
    def validate_location_presence(self):
        if not (self.state_id or self.state):
            raise ValueError("Informe o estado (state_id ou state).")
        if not (self.city_id or self.city):
            raise ValueError("Informe a cidade (city_id ou city).")
        return self


class StudentUpdate(BaseModel):
    cpf: str | None = Field(default=None, min_length=11, max_length=14)
    name: str | None = Field(default=None, min_length=3, max_length=150)
    email: str | None = Field(default=None, min_length=5, max_length=150)
    whatsapp: str | None = Field(default=None, max_length=30)
    telegram: str | None = Field(default=None, max_length=60)
    state_id: int | None = Field(default=None, gt=0)
    city_id: int | None = Field(default=None, gt=0)
    city: str | None = Field(default=None, min_length=2, max_length=100)
    state: str | None = Field(default=None, min_length=2, max_length=100)
    education_level: str | None = Field(default=None, min_length=2, max_length=40)


    @field_validator("cpf", "email", "name", "education_level")
    @classmethod
    def validate_required_updates(cls, value, info):
        if value is None or not value.strip():
            raise ValueError("Campo obrigatorio nao pode ser vazio.")
        if info.field_name == "cpf":
            return normalize_cpf(value)
        if info.field_name == "email":
            return normalize_email(value)
        return value.strip()


class StudentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    auth_user_id: str
    cpf: str
    name: str
    email: str
    whatsapp: str | None
    telegram: str | None
    state_id: int | None
    city_id: int | None
    state_code: str | None
    city: str
    state: str
    education_level: str
    last_activity_at: datetime | None
    last_activity_source: str | None
    persistence_expires_at: datetime | None
    persistence_status: str
    persistence_policy_months: int
    created_at: datetime
    updated_at: datetime


class RetentionTouchRequest(BaseModel):
    auth_user_id: str = Field(min_length=1, max_length=50)
    reason: str = Field(default="atividade", min_length=2, max_length=80)


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def get_current_user(credentials: HTTPAuthorizationCredentials = Depends(security)) -> dict:
    try:
        payload = jwt.decode(credentials.credentials, JWT_SECRET, algorithms=[JWT_ALGORITHM])
    except JWTError as exc:
        raise HTTPException(status_code=401, detail="Token invalido.") from exc

    if not payload.get("sub"):
        raise HTTPException(status_code=401, detail="Token invalido.")
    return payload


def is_admin(user: dict) -> bool:
    return user.get("role") == "admin"


def add_calendar_months(value: datetime, months: int) -> datetime:
    month_index = value.month - 1 + months
    year = value.year + (month_index // 12)
    month = (month_index % 12) + 1
    day = min(value.day, calendar.monthrange(year, month)[1])
    return value.replace(year=year, month=month, day=day)


def compute_persistence_expiration(reference: datetime | None = None) -> datetime:
    return add_calendar_months(reference or datetime.utcnow(), PERSISTENCE_POLICY_MONTHS)


def touch_student_activity(student: Student, source: str) -> None:
    reference = datetime.utcnow()
    student.last_activity_at = reference
    student.last_activity_source = source.strip()[:80]
    student.persistence_expires_at = compute_persistence_expiration(reference)
    student.persistence_status = PERSISTENCE_STATUS_ACTIVE


def sync_persistence_status(student: Student, *, now: datetime | None = None) -> bool:
    current_time = now or datetime.utcnow()
    changed = False

    if not student.last_activity_at:
        student.last_activity_at = student.updated_at or student.created_at or current_time
        changed = True

    if not student.persistence_expires_at:
        student.persistence_expires_at = compute_persistence_expiration(student.last_activity_at)
        changed = True

    next_status = (
        PERSISTENCE_STATUS_EXPIRED
        if student.persistence_expires_at and current_time > student.persistence_expires_at
        else PERSISTENCE_STATUS_ACTIVE
    )
    if student.persistence_status != next_status:
        student.persistence_status = next_status
        changed = True

    return changed


def seed_brazilian_locations(db: Session) -> None:
    existing_states = {s.code.upper(): s for s in db.query(State).all()}
    for code, name, default_cities in BRAZILIAN_STATES:
        state_obj = existing_states.get(code)
        if not state_obj:
            state_obj = State(code=code, name=name)
            db.add(state_obj)
            db.flush()
            existing_states[code] = state_obj

        existing_city_names = {
            location_key(c.name)
            for c in db.query(City).filter(City.state_id == state_obj.id).all()
        }
        for city_name in default_cities:
            if location_key(city_name) not in existing_city_names:
                db.add(City(state_id=state_obj.id, name=city_name))
    db.commit()


def resolve_state(db: Session, state_id: int | None, state_value: str | None) -> State:
    if state_id is not None:
        state_obj = db.get(State, state_id)
        if not state_obj:
            raise HTTPException(status_code=400, detail="Estado informado nao encontrado.")
        return state_obj

    if not state_value or not state_value.strip():
        raise HTTPException(status_code=400, detail="Estado e obrigatorio.")

    normalized = location_key(state_value)
    state_obj = next((item for item in db.query(State).all()
                      if normalized in (location_key(item.code), location_key(item.name))), None)
    if not state_obj:
        raise HTTPException(
            status_code=400,
            detail=f"Estado invalido: '{state_value}'. Utilize uma UF brasileira valida (ex: SP, RS, RJ) ou selecione da lista.",
        )
    return state_obj


def find_city(db: Session, state_id: int, name: str) -> City | None:
    # Serializa novas cidades por UF no PostgreSQL, evitando duplicidades concorrentes.
    db.query(State).filter(State.id == state_id).with_for_update().one()
    key = location_key(name)
    return next((c for c in db.query(City).filter(City.state_id == state_id).order_by(City.id).all()
                 if location_key(c.name) == key), None)


def resolve_city(db: Session, state_obj: State, city_id: int | None, city_value: str | None) -> City:
    if city_id is not None:
        city_obj = db.get(City, city_id)
        if not city_obj:
            raise HTTPException(status_code=400, detail="Cidade informada nao encontrada.")
        if city_obj.state_id != state_obj.id:
            raise HTTPException(status_code=400, detail="A cidade selecionada nao pertence ao estado informado.")
        return city_obj

    if not city_value or not city_value.strip():
        raise HTTPException(status_code=400, detail="Cidade e obrigatoria.")

    normalized = " ".join(city_value.split())
    city_obj = find_city(db, state_obj.id, normalized)
    if not city_obj:
        city_obj = City(state_id=state_obj.id, name=normalized)
        db.add(city_obj)
        db.flush()
    return city_obj


def serialize_city(city: City) -> CityResponse:
    return CityResponse(
        id=city.id,
        state_id=city.state_id,
        state_code=city.state.code,
        state_name=city.state.name,
        name=city.name,
    )


def serialize_student(student: Student) -> StudentResponse:
    sync_persistence_status(student)
    state_code = student.state_ref.code if student.state_ref else None
    state_name = student.state_ref.name if student.state_ref else student.state
    city_name = student.city_ref.name if student.city_ref else student.city
    return StudentResponse(
        id=student.id,
        auth_user_id=student.auth_user_id,
        cpf=student.cpf,
        name=student.name,
        email=student.email,
        whatsapp=student.whatsapp,
        telegram=student.telegram,
        state_id=student.state_id,
        city_id=student.city_id,
        state_code=state_code,
        city=city_name,
        state=state_code or state_name,
        education_level=student.education_level,
        last_activity_at=student.last_activity_at,
        last_activity_source=student.last_activity_source,
        persistence_expires_at=student.persistence_expires_at,
        persistence_status=student.persistence_status,
        persistence_policy_months=PERSISTENCE_POLICY_MONTHS,
        created_at=student.created_at,
        updated_at=student.updated_at,
    )


def run_migrations():
    if engine.dialect.name == "sqlite":
        return

    with engine.begin() as connection:
        connection.execute(text("ALTER TABLE students ADD COLUMN IF NOT EXISTS state_id INTEGER REFERENCES states(id);"))
        connection.execute(text("ALTER TABLE students ADD COLUMN IF NOT EXISTS city_id INTEGER REFERENCES cities(id);"))
        connection.execute(text("ALTER TABLE students ADD COLUMN IF NOT EXISTS education_level VARCHAR(40) NOT NULL DEFAULT 'medio';"))
        connection.execute(text("ALTER TABLE students ADD COLUMN IF NOT EXISTS last_activity_at TIMESTAMP;"))
        connection.execute(text("ALTER TABLE students ADD COLUMN IF NOT EXISTS last_activity_source VARCHAR(80);"))
        connection.execute(text("ALTER TABLE students ADD COLUMN IF NOT EXISTS persistence_expires_at TIMESTAMP;"))
        connection.execute(
            text(
                f"ALTER TABLE students ADD COLUMN IF NOT EXISTS persistence_status VARCHAR(20) NOT NULL DEFAULT '{PERSISTENCE_STATUS_ACTIVE}';"
            )
        )
        connection.execute(text("CREATE INDEX IF NOT EXISTS idx_students_state_id ON students(state_id);"))
        connection.execute(text("CREATE INDEX IF NOT EXISTS idx_students_city_id ON students(city_id);"))
        connection.execute(
            text(
                """
                UPDATE students
                SET
                    last_activity_at = COALESCE(last_activity_at, updated_at, created_at, CURRENT_TIMESTAMP),
                    last_activity_source = COALESCE(last_activity_source, 'migracao_inicial'),
                    persistence_expires_at = COALESCE(
                        persistence_expires_at,
                        COALESCE(last_activity_at, updated_at, created_at, CURRENT_TIMESTAMP) + INTERVAL '6 months'
                    ),
                    persistence_status = CASE
                        WHEN COALESCE(
                            persistence_expires_at,
                            COALESCE(last_activity_at, updated_at, created_at, CURRENT_TIMESTAMP) + INTERVAL '6 months'
                        ) < CURRENT_TIMESTAMP THEN 'expired'
                        ELSE 'active'
                    END
                """
            )
        )


def backfill_student_locations(db: Session) -> None:
    students = db.query(Student).filter(or_(Student.state_id.is_(None), Student.city_id.is_(None))).all()
    if not students:
        return
    for student in students:
        try:
            state_obj = resolve_state(db, student.state_id, student.state)
            city_obj = resolve_city(db, state_obj, student.city_id, student.city)
            student.state_id = state_obj.id
            student.city_id = city_obj.id
            student.state = state_obj.code
            student.city = city_obj.name
        except HTTPException:
            logger.warning("Nao foi possivel normalizar localizacao legada do aluno id=%s", student.id)
    db.commit()


@app.on_event("startup")
def on_startup():
    Base.metadata.create_all(bind=engine)
    run_migrations()
    db = SessionLocal()
    try:
        seed_brazilian_locations(db)
        backfill_student_locations(db)
    finally:
        db.close()
    logger.info("user-service iniciado com normalizacao de cidades e estados.")


@app.exception_handler(Exception)
async def unhandled_exception_handler(_, exc: Exception):
    logger.exception("Erro inesperado: %s", exc)
    return JSONResponse(status_code=500, content={"detail": "Erro interno no user-service."})


@app.get("/health")
def health():
    return {"status": "ok", "service": "user-service"}


@app.get("/users/locations/states", response_model=list[StateResponse])
def list_states(
    current_user: dict = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _ = current_user
    return db.query(State).order_by(State.name.asc()).all()


@app.get("/users/locations/cities", response_model=list[CityResponse])
def list_cities(
    state_id: int | None = Query(default=None, gt=0),
    state_code: str | None = Query(default=None, min_length=2, max_length=2),
    search: str | None = Query(default=None, max_length=100),
    current_user: dict = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _ = current_user
    query = db.query(City).join(State, City.state_id == State.id)
    if state_id is not None:
        query = query.filter(City.state_id == state_id)
    if state_code:
        query = query.filter(func.upper(State.code) == state_code.strip().upper())
    if search and search.strip():
        query = query.filter(func.lower(City.name).contains(search.strip().lower()))

    cities = query.order_by(City.name.asc()).all()
    return [serialize_city(city) for city in cities]


@app.post("/users/locations/cities", response_model=CityResponse, status_code=status.HTTP_201_CREATED)
def create_city(
    payload: CityCreate,
    current_user: dict = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if not is_admin(current_user):
        raise HTTPException(status_code=403, detail="Apenas administradores podem cadastrar cidades.")

    state_obj = resolve_state(db, payload.state_id, payload.state_code)
    existing = find_city(db, state_obj.id, payload.name)
    if existing:
        raise HTTPException(status_code=409, detail="Cidade ja cadastrada neste estado.")

    city = City(state_id=state_obj.id, name=" ".join(payload.name.split()))
    db.add(city)
    db.commit()
    db.refresh(city)
    return serialize_city(city)


@app.get("/users", response_model=list[StudentResponse])
def list_users(
    cpf: str | None = Query(default=None),
    auth_user_id: str | None = Query(default=None),
    current_user: dict = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    query = db.query(Student)

    if cpf:
        try:
            cpf = normalize_cpf(cpf)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        query = query.filter(Student.cpf == cpf)
    if auth_user_id:
        query = query.filter(Student.auth_user_id == auth_user_id)

    if not is_admin(current_user):
        query = query.filter(Student.auth_user_id == current_user["sub"])

    students = query.order_by(Student.created_at.desc()).all()
    changed = False
    for student in students:
        changed = sync_persistence_status(student) or changed
    if changed:
        db.commit()

    return [serialize_student(student) for student in students]


@app.post("/users", response_model=StudentResponse, status_code=status.HTTP_201_CREATED)
def create_user(
    payload: StudentBase,
    current_user: dict = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if not is_admin(current_user) and payload.auth_user_id != current_user["sub"]:
        raise HTTPException(status_code=403, detail="Voce so pode criar o proprio perfil.")

    existing = db.query(Student).filter(
        or_(
            Student.auth_user_id == payload.auth_user_id,
            Student.cpf == payload.cpf,
            Student.email == payload.email.strip().lower(),
        )
    ).first()
    if existing:
        raise HTTPException(status_code=409, detail="Perfil ja existente para este usuario, CPF ou email.")

    state_obj = resolve_state(db, payload.state_id, payload.state)
    city_obj = resolve_city(db, state_obj, payload.city_id, payload.city)

    student = Student(
        auth_user_id=payload.auth_user_id,
        cpf=payload.cpf,
        name=payload.name.strip(),
        email=payload.email.strip().lower(),
        whatsapp=payload.whatsapp,
        telegram=payload.telegram,
        state_id=state_obj.id,
        city_id=city_obj.id,
        city=city_obj.name,
        state=state_obj.code,
        education_level=payload.education_level.strip().lower(),
    )
    touch_student_activity(student, "perfil_criado")
    db.add(student)

    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail="Nao foi possivel criar o aluno.") from exc

    db.refresh(student)
    logger.info("Aluno criado: id=%s", student.id)
    return serialize_student(student)


@app.put("/users/{user_id}", response_model=StudentResponse)
def update_user(
    user_id: int,
    payload: StudentUpdate,
    current_user: dict = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    student = db.get(Student, user_id)
    if not student:
        raise HTTPException(status_code=404, detail="Aluno nao encontrado.")

    if not is_admin(current_user) and student.auth_user_id != current_user["sub"]:
        raise HTTPException(status_code=403, detail="Voce nao pode editar este perfil.")

    updates = payload.model_dump(exclude_unset=True)
    if "email" in updates and updates["email"]:
        updates["email"] = updates["email"].strip().lower()

    if "cpf" in updates or "email" in updates:
        conflict = db.query(Student).filter(
            Student.id != user_id,
            or_(
                Student.cpf == updates.get("cpf", student.cpf),
                Student.email == updates.get("email", student.email),
            ),
        ).first()
        if conflict:
            raise HTTPException(status_code=409, detail="CPF ou email ja utilizado.")

    location_keys = {"state_id", "city_id", "state", "city"}
    if location_keys.intersection(updates.keys()):
        target_state_id = updates.pop("state_id", None)
        target_state_val = updates.pop("state", None)
        target_city_id = updates.pop("city_id", None)
        target_city_val = updates.pop("city", None)

        state_obj = resolve_state(
            db,
            target_state_id if target_state_id is not None else (student.state_id if target_state_val is None else None),
            target_state_val if target_state_val is not None else (student.state if target_state_id is None else None),
        )
        city_obj = resolve_city(
            db,
            state_obj,
            target_city_id if target_city_id is not None else (student.city_id if target_city_val is None and state_obj.id == student.state_id else None),
            target_city_val if target_city_val is not None else (student.city if target_city_id is None else None),
        )
        student.state_id = state_obj.id
        student.city_id = city_obj.id
        student.state = state_obj.code
        student.city = city_obj.name

    for key, value in updates.items():
        setattr(student, key, value.strip() if isinstance(value, str) else value)

    touch_student_activity(student, "perfil_atualizado")

    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail="Nao foi possivel atualizar o aluno.") from exc

    db.refresh(student)
    logger.info("Aluno atualizado: id=%s", student.id)
    return serialize_student(student)


@app.delete("/users/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_user(
    user_id: int,
    current_user: dict = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    student = db.get(Student, user_id)
    if not student:
        raise HTTPException(status_code=404, detail="Aluno nao encontrado.")

    if not is_admin(current_user) and student.auth_user_id != current_user["sub"]:
        raise HTTPException(status_code=403, detail="Voce nao pode remover este perfil.")

    db.delete(student)
    db.commit()
    logger.info("Aluno removido: id=%s", student.id)
    return None


@app.post("/users/retention/touch", response_model=StudentResponse)
def touch_user_retention(
    payload: RetentionTouchRequest,
    current_user: dict = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if not is_admin(current_user) and payload.auth_user_id != current_user["sub"]:
        raise HTTPException(status_code=403, detail="Voce nao pode atualizar a persistencia deste perfil.")

    student = db.query(Student).filter(Student.auth_user_id == payload.auth_user_id).first()
    if not student:
        raise HTTPException(status_code=404, detail="Aluno nao encontrado para atualizar a persistencia.")

    touch_student_activity(student, payload.reason.strip().lower())
    db.commit()
    db.refresh(student)
    logger.info("Persistencia atualizada: auth_user_id=%s motivo=%s", student.auth_user_id, payload.reason)
    return serialize_student(student)
