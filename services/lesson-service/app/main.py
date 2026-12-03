import json
import logging
import os
from datetime import datetime
from decimal import Decimal
from pathlib import Path
from uuid import uuid4

import requests
from fastapi import Depends, FastAPI, File, Form, HTTPException, UploadFile, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from fastapi.staticfiles import StaticFiles
from jose import JWTError, jwt
from pydantic import BaseModel, ConfigDict, Field, model_validator
from sqlalchemy import Boolean, Column, DateTime, ForeignKey, Integer, Numeric, String, Text, UniqueConstraint, create_engine, func, text
from sqlalchemy.orm import Session, declarative_base, relationship, sessionmaker


logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s - %(message)s",
)
logger = logging.getLogger("lesson-service")

DATABASE_URL = os.getenv("DATABASE_URL", "postgresql://lesson_user:lesson_pass@localhost:5432/lesson_db")
JWT_SECRET = os.getenv("JWT_SECRET", "super-secret-jwt-key")
JWT_ALGORITHM = os.getenv("JWT_ALGORITHM", "HS256")
UPLOAD_DIR = Path(os.getenv("UPLOAD_DIR", "uploads"))
PUBLIC_ASSET_BASE_URL = os.getenv("PUBLIC_ASSET_BASE_URL", "http://localhost:8080").rstrip("/")
COURSE_SERVICE_URL = os.getenv("COURSE_SERVICE_URL", "http://localhost:8003")
MAX_ASSET_SIZE_MB = int(os.getenv("MAX_ASSET_SIZE_MB", "100"))
MAX_ASSET_SIZE_BYTES = MAX_ASSET_SIZE_MB * 1024 * 1024
REQUEST_TIMEOUT = 8

engine = create_engine(DATABASE_URL, pool_pre_ping=True)
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)
Base = declarative_base()
security = HTTPBearer()

app = FastAPI(title="lesson-service", version="2.0.0", description="Gestao de aulas, cards, sequencia didatica e prova ENADE (30 questoes).")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
app.mount("/lessons/assets/files", StaticFiles(directory=str(UPLOAD_DIR)), name="lesson-assets")

LESSON_TYPES = {
    "video": 30,
    "texto": 30,
    "atividade": 60,
}
MAX_LESSONS_PER_COURSE = 40
ENADE_REQUIRED_QUESTIONS = 30
VALID_OPTIONS = {"A", "B", "C", "D", "E"}

CARD_TYPES = {"texto", "imagem", "video", "pdf", "link", "embed"}
UPLOADABLE_CARD_TYPES = {"imagem", "video", "pdf"}
ALLOWED_ASSET_EXTENSIONS = {
    ".png": "imagem",
    ".jpg": "imagem",
    ".jpeg": "imagem",
    ".webp": "imagem",
    ".gif": "imagem",
    ".pdf": "pdf",
    ".mp4": "video",
    ".webm": "video",
    ".ogg": "video",
    ".mov": "video",
}


class Lesson(Base):
    __tablename__ = "lessons"
    __table_args__ = (UniqueConstraint("course_id", "order_index", name="uq_course_order"),)

    id = Column(Integer, primary_key=True, index=True)
    course_id = Column(Integer, nullable=False, index=True)
    title = Column(String(150), nullable=False)
    description = Column(Text, nullable=False)
    type = Column(String(20), nullable=False)
    order_index = Column(Integer, nullable=False)
    release_week = Column(Integer, nullable=False)
    duration_minutes = Column(Integer, nullable=False)
    price = Column(Numeric(10, 2), nullable=False, default=0)
    content = Column(Text, nullable=True)
    cards_json = Column(Text, nullable=False, default="[]")
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)

    enade_exam = relationship("EnadeExam", back_populates="lesson", uselist=False, cascade="all, delete-orphan")


class EnadeExam(Base):
    __tablename__ = "enade_exams"

    id = Column(Integer, primary_key=True, index=True)
    lesson_id = Column(Integer, ForeignKey("lessons.id", ondelete="CASCADE"), unique=True, nullable=False, index=True)
    title = Column(String(180), nullable=False)
    instructions = Column(Text, nullable=True)
    total_questions = Column(Integer, nullable=False, default=ENADE_REQUIRED_QUESTIONS)
    passing_score = Column(Numeric(5, 2), nullable=False, default=Decimal("60.00"))
    max_attempts = Column(Integer, nullable=False, default=3)
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)
    updated_at = Column(DateTime, nullable=False, default=datetime.utcnow, onupdate=datetime.utcnow)

    lesson = relationship("Lesson", back_populates="enade_exam")
    questions = relationship(
        "EnadeQuestion",
        back_populates="exam",
        cascade="all, delete-orphan",
        order_by="EnadeQuestion.question_number",
    )


class EnadeQuestion(Base):
    __tablename__ = "enade_questions"
    __table_args__ = (UniqueConstraint("exam_id", "question_number", name="uq_exam_question_number"),)

    id = Column(Integer, primary_key=True, index=True)
    exam_id = Column(Integer, ForeignKey("enade_exams.id", ondelete="CASCADE"), nullable=False, index=True)
    question_number = Column(Integer, nullable=False)
    competency_area = Column(String(60), nullable=False, default="componente_especifico")
    context_text = Column(Text, nullable=True)
    statement = Column(Text, nullable=False)
    option_a = Column(Text, nullable=False)
    option_b = Column(Text, nullable=False)
    option_c = Column(Text, nullable=False)
    option_d = Column(Text, nullable=False)
    option_e = Column(Text, nullable=False)
    correct_option = Column(String(1), nullable=False)
    explanation = Column(Text, nullable=True)

    exam = relationship("EnadeExam", back_populates="questions")


class EnadeAttempt(Base):
    __tablename__ = "enade_attempts"

    id = Column(Integer, primary_key=True, index=True)
    exam_id = Column(Integer, ForeignKey("enade_exams.id", ondelete="CASCADE"), nullable=False, index=True)
    lesson_id = Column(Integer, nullable=False, index=True)
    user_id = Column(String(50), nullable=False, index=True)
    attempt_number = Column(Integer, nullable=False)
    answers_json = Column(Text, nullable=False)
    correct_count = Column(Integer, nullable=False)
    total_questions = Column(Integer, nullable=False, default=ENADE_REQUIRED_QUESTIONS)
    score = Column(Numeric(5, 2), nullable=False)
    passed = Column(Boolean, nullable=False, default=False)
    submitted_at = Column(DateTime, nullable=False, default=datetime.utcnow)


class LessonCard(BaseModel):
    title: str = Field(min_length=1, max_length=120)
    body: str | None = Field(default=None, max_length=4000)
    asset_type: str = Field(default="texto", pattern="^(texto|imagem|video|pdf|link|embed)$")
    asset_url: str | None = Field(default=None, max_length=1000)
    button_label: str | None = Field(default=None, max_length=60)

    @model_validator(mode="after")
    def validate_card_payload(self):
        if self.asset_type not in CARD_TYPES:
            raise ValueError("Tipo de card invalido.")

        if self.asset_type == "texto" and not (self.body and self.body.strip()):
            raise ValueError("Cards de texto precisam de conteudo.")

        if self.asset_type != "texto" and not (self.asset_url and self.asset_url.strip()):
            raise ValueError("Cards com midia precisam de uma URL.")

        return self


class LessonCreate(BaseModel):
    course_id: int = Field(gt=0)
    title: str = Field(min_length=3, max_length=150)
    description: str = Field(min_length=10)
    type: str = Field(pattern="^(video|texto|atividade)$")
    order_index: int | None = Field(default=None, gt=0, le=MAX_LESSONS_PER_COURSE)
    price: Decimal = Field(default=Decimal("0.00"), ge=0, max_digits=10, decimal_places=2)
    content: str | None = None
    cards: list[LessonCard] = Field(default_factory=list, min_length=1, max_length=20)


class LessonResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    course_id: int
    title: str
    description: str
    type: str
    order_index: int
    release_week: int
    duration_minutes: int
    price: Decimal
    content: str | None
    cards: list[LessonCard]
    has_exam: bool = False
    exam_passing_score: float | None = None
    exam_max_attempts: int | None = None
    created_at: datetime


class LessonAssetUploadResponse(BaseModel):
    asset_type: str
    asset_url: str
    filename: str
    content_type: str | None
    size_bytes: int


class EnadeQuestionInput(BaseModel):
    question_number: int = Field(ge=1, le=ENADE_REQUIRED_QUESTIONS)
    competency_area: str = Field(default="componente_especifico", pattern="^(formacao_geral|componente_especifico)$")
    context_text: str | None = Field(default=None, max_length=4000)
    statement: str = Field(min_length=5, max_length=4000)
    option_a: str = Field(min_length=1, max_length=1000)
    option_b: str = Field(min_length=1, max_length=1000)
    option_c: str = Field(min_length=1, max_length=1000)
    option_d: str = Field(min_length=1, max_length=1000)
    option_e: str = Field(min_length=1, max_length=1000)
    correct_option: str = Field(pattern="^[A-Ea-e]$")
    explanation: str | None = Field(default=None, max_length=2000)


class EnadeExamCreate(BaseModel):
    title: str = Field(min_length=3, max_length=180)
    instructions: str | None = Field(default=None, max_length=4000)
    passing_score: Decimal = Field(default=Decimal("60.00"), gt=0, le=100)
    max_attempts: int = Field(default=3, ge=1, le=10)
    questions: list[EnadeQuestionInput]

    @model_validator(mode="after")
    def validate_thirty_questions(self):
        if len(self.questions) != ENADE_REQUIRED_QUESTIONS:
            raise ValueError(f"A prova ENADE deve conter exatamente {ENADE_REQUIRED_QUESTIONS} questoes objetivas.")
        numbers = sorted(q.question_number for q in self.questions)
        if numbers != list(range(1, ENADE_REQUIRED_QUESTIONS + 1)):
            raise ValueError("As questoes devem estar numeradas sequencialmente de 1 a 30 sem repeticao.")
        return self


class EnadeAttemptSubmit(BaseModel):
    answers: dict[str, str] = Field(description="Mapa {numero_questao: 'A'|'B'|'C'|'D'|'E'} para as 30 questoes.")


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def infer_asset_type_from_extension(filename: str) -> str:
    extension = Path(filename).suffix.lower()
    asset_type = ALLOWED_ASSET_EXTENSIONS.get(extension)
    if not asset_type:
        raise HTTPException(
            status_code=400,
            detail="Formato de arquivo nao suportado. Envie imagem, video ou PDF.",
        )
    return asset_type


def build_public_asset_url(relative_path: Path) -> str:
    return f"{PUBLIC_ASSET_BASE_URL}/lessons/assets/files/{relative_path.as_posix()}"


def save_uploaded_asset(file: UploadFile, requested_asset_type: str | None) -> LessonAssetUploadResponse:
    original_name = (file.filename or "").strip()
    if not original_name:
        raise HTTPException(status_code=400, detail="Arquivo invalido para upload.")

    inferred_asset_type = infer_asset_type_from_extension(original_name)
    asset_type = (requested_asset_type or inferred_asset_type).strip().lower()
    if asset_type not in UPLOADABLE_CARD_TYPES:
        raise HTTPException(status_code=400, detail="Upload disponivel apenas para imagem, video ou PDF.")
    if asset_type != inferred_asset_type:
        raise HTTPException(status_code=400, detail="O tipo do card nao corresponde ao arquivo enviado.")

    extension = Path(original_name).suffix.lower()
    target_directory = UPLOAD_DIR / asset_type
    target_directory.mkdir(parents=True, exist_ok=True)
    stored_filename = f"{datetime.utcnow().strftime('%Y%m%d%H%M%S')}-{uuid4().hex}{extension}"
    target_path = target_directory / stored_filename
    size_bytes = 0

    try:
        with target_path.open("wb") as output_stream:
            while chunk := file.file.read(1024 * 1024):
                size_bytes += len(chunk)
                if size_bytes > MAX_ASSET_SIZE_BYTES:
                    raise HTTPException(
                        status_code=413,
                        detail=f"Arquivo excede o limite de {MAX_ASSET_SIZE_MB} MB.",
                    )
                output_stream.write(chunk)
    except Exception:
        if target_path.exists():
            target_path.unlink()
        raise
    finally:
        file.file.close()

    relative_path = Path(asset_type) / stored_filename
    return LessonAssetUploadResponse(
        asset_type=asset_type,
        asset_url=build_public_asset_url(relative_path),
        filename=original_name,
        content_type=file.content_type,
        size_bytes=size_bytes,
    )


def parse_cards(raw_cards: str | None) -> list[LessonCard]:
    if not raw_cards:
        return []

    try:
        parsed = json.loads(raw_cards)
    except json.JSONDecodeError:
        logger.warning("cards_json invalido encontrado. Retornando lista vazia.")
        return []

    if not isinstance(parsed, list):
        return []

    cards: list[LessonCard] = []
    for item in parsed:
        try:
            cards.append(LessonCard(**item))
        except Exception as exc:
            logger.warning("Card invalido ignorado durante serializacao: %s", exc)
    return cards


def serialize_lesson(lesson: Lesson) -> LessonResponse:
    cards = parse_cards(lesson.cards_json)
    fallback_content = lesson.content
    if not fallback_content:
        first_text_card = next((card.body for card in cards if card.asset_type == "texto" and card.body), None)
        fallback_content = first_text_card

    exam = lesson.enade_exam
    return LessonResponse(
        id=lesson.id,
        course_id=lesson.course_id,
        title=lesson.title,
        description=lesson.description,
        type=lesson.type,
        order_index=lesson.order_index,
        release_week=lesson.release_week,
        duration_minutes=lesson.duration_minutes,
        price=lesson.price,
        content=fallback_content,
        cards=cards,
        has_exam=exam is not None,
        exam_passing_score=float(exam.passing_score) if exam else None,
        exam_max_attempts=exam.max_attempts if exam else None,
        created_at=lesson.created_at,
    )


def serialize_exam(exam: EnadeExam, *, include_answer_key: bool) -> dict:
    return {
        "id": exam.id,
        "lesson_id": exam.lesson_id,
        "title": exam.title,
        "instructions": exam.instructions,
        "total_questions": exam.total_questions,
        "passing_score": float(exam.passing_score),
        "max_attempts": exam.max_attempts,
        "questions": [
            {
                "question_number": q.question_number,
                "competency_area": q.competency_area,
                "context_text": q.context_text,
                "statement": q.statement,
                "options": {
                    "A": q.option_a,
                    "B": q.option_b,
                    "C": q.option_c,
                    "D": q.option_d,
                    "E": q.option_e,
                },
                **({"correct_option": q.correct_option, "explanation": q.explanation} if include_answer_key else {}),
            }
            for q in exam.questions
        ],
    }


def build_enade_template_questions(lesson_title: str) -> list[EnadeQuestionInput]:
    questions: list[EnadeQuestionInput] = []
    for num in range(1, ENADE_REQUIRED_QUESTIONS + 1):
        area = "formacao_geral" if num <= 8 else "componente_especifico"
        correct = ["A", "B", "C", "D", "E"][(num - 1) % 5]
        questions.append(
            EnadeQuestionInput(
                question_number=num,
                competency_area=area,
                context_text=f"Situacao-problema padrao ENADE #{num:02d} contextualizada para '{lesson_title}'.",
                statement=f"Questao {num:02d} ({area.replace('_', ' ')}): Considerando o cenario descrito, assinale a alternativa correta.",
                option_a=f"Alternativa A da questao {num:02d}.",
                option_b=f"Alternativa B da questao {num:02d}.",
                option_c=f"Alternativa C da questao {num:02d}.",
                option_d=f"Alternativa D da questao {num:02d}.",
                option_e=f"Alternativa E da questao {num:02d}.",
                correct_option=correct,
                explanation=f"Gabarito oficial ({correct}) da questao {num:02d} conforme matriz ENADE.",
            )
        )
    return questions


def get_current_user(credentials: HTTPAuthorizationCredentials = Depends(security)) -> dict:
    try:
        payload = jwt.decode(credentials.credentials, JWT_SECRET, algorithms=[JWT_ALGORITHM])
    except JWTError as exc:
        raise HTTPException(status_code=401, detail="Token invalido.") from exc

    if not payload.get("sub"):
        raise HTTPException(status_code=401, detail="Token invalido.")
    return payload


def ensure_admin(current_user: dict):
    if current_user.get("role") != "admin":
        raise HTTPException(status_code=403, detail="Apenas administradores podem executar esta operacao.")


def get_raw_token(credentials: HTTPAuthorizationCredentials = Depends(security)) -> str:
    return credentials.credentials


def fetch_service_json(url: str, token: str):
    try:
        response = requests.get(
            url,
            headers={"Authorization": f"Bearer {token}"},
            timeout=REQUEST_TIMEOUT,
        )
    except requests.RequestException as exc:
        raise HTTPException(status_code=503, detail=f"Falha ao acessar dependencia: {url}") from exc

    if response.status_code == 404:
        raise HTTPException(status_code=404, detail="Curso nao encontrado.")
    if response.status_code >= 400:
        try:
            detail = response.json().get("detail", "Erro em servico dependente.")
        except ValueError:
            detail = "Erro em servico dependente."
        raise HTTPException(status_code=502, detail=detail)
    return response.json()


def run_migrations():
    if engine.dialect.name == "sqlite":
        return

    with engine.begin() as connection:
        connection.execute(text("ALTER TABLE lessons ADD COLUMN IF NOT EXISTS cards_json TEXT NOT NULL DEFAULT '[]';"))
        connection.execute(text("ALTER TABLE lessons ADD COLUMN IF NOT EXISTS price NUMERIC(10, 2) NOT NULL DEFAULT 0;"))


def migrate_legacy_content(db: Session):
    legacy_lessons = (
        db.query(Lesson)
        .filter((Lesson.cards_json == "[]") | (Lesson.cards_json.is_(None)))
        .filter(Lesson.content.isnot(None))
        .all()
    )

    if not legacy_lessons:
        return

    for lesson in legacy_lessons:
        lesson.cards_json = json.dumps(
            [
                {
                    "title": "Conteudo principal",
                    "body": lesson.content,
                    "asset_type": "texto",
                    "asset_url": None,
                    "button_label": None,
                }
            ],
            ensure_ascii=False,
        )

    db.commit()
    logger.info("Migracao de conteudo legado concluida para %s aulas.", len(legacy_lessons))


@app.on_event("startup")
def on_startup():
    Base.metadata.create_all(bind=engine)
    run_migrations()
    db = SessionLocal()
    try:
        migrate_legacy_content(db)
    finally:
        db.close()
    logger.info("lesson-service iniciado com modulo ENADE (30 questoes).")


@app.exception_handler(Exception)
async def unhandled_exception_handler(_, exc: Exception):
    logger.exception("Erro inesperado: %s", exc)
    return JSONResponse(status_code=500, content={"detail": "Erro interno no lesson-service."})


@app.get("/health")
def health():
    return {"status": "ok", "service": "lesson-service"}


@app.post("/lessons/assets/upload", response_model=LessonAssetUploadResponse, status_code=status.HTTP_201_CREATED)
def upload_lesson_asset(
    file: UploadFile = File(...),
    asset_type: str | None = Form(default=None),
    current_user: dict = Depends(get_current_user),
):
    ensure_admin(current_user)
    upload_response = save_uploaded_asset(file, asset_type)
    logger.info(
        "Arquivo de aula enviado: nome=%s tipo=%s tamanho=%s",
        upload_response.filename,
        upload_response.asset_type,
        upload_response.size_bytes,
    )
    return upload_response


@app.get("/lessons/course/{course_id}", response_model=list[LessonResponse])
def list_lessons_by_course(
    course_id: int,
    current_user: dict = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _ = current_user
    lessons = db.query(Lesson).filter(Lesson.course_id == course_id).order_by(Lesson.order_index.asc()).all()
    return [serialize_lesson(lesson) for lesson in lessons]


@app.get("/lessons/{lesson_id}", response_model=LessonResponse)
def get_lesson(
    lesson_id: int,
    current_user: dict = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _ = current_user
    lesson = db.get(Lesson, lesson_id)
    if not lesson:
        raise HTTPException(status_code=404, detail="Aula nao encontrada.")
    return serialize_lesson(lesson)


@app.post("/lessons", response_model=LessonResponse, status_code=status.HTTP_201_CREATED)
def create_lesson(
    payload: LessonCreate,
    current_user: dict = Depends(get_current_user),
    token: str = Depends(get_raw_token),
    db: Session = Depends(get_db),
):
    ensure_admin(current_user)
    course = fetch_service_json(f"{COURSE_SERVICE_URL}/courses/{payload.course_id}", token)
    if course.get("is_deleted"):
        raise HTTPException(status_code=404, detail="Curso removido do catalogo.")

    next_order = (db.query(func.max(Lesson.order_index)).filter(Lesson.course_id == payload.course_id).scalar() or 0) + 1
    order_index = payload.order_index or next_order
    if order_index > MAX_LESSONS_PER_COURSE:
        raise HTTPException(status_code=400, detail="Cada curso pode ter no maximo 40 aulas.")

    conflict = (
        db.query(Lesson)
        .filter(Lesson.course_id == payload.course_id, Lesson.order_index == order_index)
        .first()
    )
    if conflict:
        raise HTTPException(status_code=409, detail="Ja existe aula nesta ordem para o curso.")

    cards_payload = [card.model_dump() for card in payload.cards]
    fallback_content = payload.content.strip() if payload.content else None
    if not fallback_content:
        fallback_content = next((card.body.strip() for card in payload.cards if card.asset_type == "texto" and card.body), None)

    lesson = Lesson(
        course_id=payload.course_id,
        title=payload.title.strip(),
        description=payload.description.strip(),
        type=payload.type,
        order_index=order_index,
        release_week=order_index,
        duration_minutes=LESSON_TYPES[payload.type],
        price=payload.price,
        content=fallback_content,
        cards_json=json.dumps(cards_payload, ensure_ascii=False),
    )
    db.add(lesson)
    db.commit()
    db.refresh(lesson)
    logger.info("Aula criada: curso=%s ordem=%s cards=%s", lesson.course_id, lesson.order_index, len(cards_payload))
    return serialize_lesson(lesson)


@app.post("/lessons/{lesson_id}/exam", status_code=status.HTTP_201_CREATED)
def upsert_enade_exam(
    lesson_id: int,
    payload: EnadeExamCreate,
    current_user: dict = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    ensure_admin(current_user)
    lesson = db.get(Lesson, lesson_id)
    if not lesson:
        raise HTTPException(status_code=404, detail="Aula nao encontrada.")
    if lesson.type != "atividade":
        raise HTTPException(status_code=400, detail="A prova ENADE so pode ser associada a aulas do tipo 'atividade'.")

    existing = db.query(EnadeExam).filter(EnadeExam.lesson_id == lesson_id).first()
    if existing:
        db.delete(existing)
        db.flush()

    exam = EnadeExam(
        lesson_id=lesson_id,
        title=payload.title.strip(),
        instructions=payload.instructions.strip() if payload.instructions else None,
        total_questions=ENADE_REQUIRED_QUESTIONS,
        passing_score=payload.passing_score,
        max_attempts=payload.max_attempts,
    )
    db.add(exam)
    db.flush()

    for q in sorted(payload.questions, key=lambda item: item.question_number):
        db.add(
            EnadeQuestion(
                exam_id=exam.id,
                question_number=q.question_number,
                competency_area=q.competency_area,
                context_text=q.context_text,
                statement=q.statement.strip(),
                option_a=q.option_a.strip(),
                option_b=q.option_b.strip(),
                option_c=q.option_c.strip(),
                option_d=q.option_d.strip(),
                option_e=q.option_e.strip(),
                correct_option=q.correct_option.upper(),
                explanation=q.explanation,
            )
        )

    db.commit()
    db.refresh(exam)
    logger.info("Prova ENADE (30 questoes) salva para lesson_id=%s", lesson_id)
    return serialize_exam(exam, include_answer_key=True)


@app.post("/lessons/{lesson_id}/exam/template", status_code=status.HTTP_201_CREATED)
def create_enade_template(
    lesson_id: int,
    passing_score: Decimal = Decimal("60.00"),
    max_attempts: int = 3,
    current_user: dict = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    ensure_admin(current_user)
    lesson = db.get(Lesson, lesson_id)
    if not lesson:
        raise HTTPException(status_code=404, detail="Aula nao encontrada.")
    payload = EnadeExamCreate(
        title=f"Avaliacao ENADE - {lesson.title}",
        instructions="Responda as 30 questoes objetivas (8 de Formacao Geral e 22 de Componente Especifico).",
        passing_score=passing_score,
        max_attempts=max_attempts,
        questions=build_enade_template_questions(lesson.title),
    )
    return upsert_enade_exam(lesson_id, payload, current_user, db)


@app.get("/lessons/{lesson_id}/exam")
def get_enade_exam(
    lesson_id: int,
    current_user: dict = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    exam = db.query(EnadeExam).filter(EnadeExam.lesson_id == lesson_id).first()
    if not exam:
        raise HTTPException(status_code=404, detail="Prova ENADE nao cadastrada para esta aula.")
    return serialize_exam(exam, include_answer_key=(current_user.get("role") == "admin"))


@app.post("/lessons/{lesson_id}/exam/attempts", status_code=status.HTTP_201_CREATED)
def submit_enade_attempt(
    lesson_id: int,
    payload: EnadeAttemptSubmit,
    current_user: dict = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    exam = db.query(EnadeExam).filter(EnadeExam.lesson_id == lesson_id).first()
    if not exam:
        raise HTTPException(status_code=404, detail="Prova ENADE nao cadastrada para esta aula.")

    user_id = str(current_user["sub"])
    previous_attempts = (
        db.query(EnadeAttempt)
        .filter(EnadeAttempt.exam_id == exam.id, EnadeAttempt.user_id == user_id)
        .order_by(EnadeAttempt.attempt_number.asc())
        .all()
    )
    if len(previous_attempts) >= exam.max_attempts and current_user.get("role") != "admin":
        raise HTTPException(status_code=400, detail=f"Limite maximo de {exam.max_attempts} tentativas atingido.")

    normalized_answers: dict[int, str] = {}
    for k, v in payload.answers.items():
        try:
            q_num = int(k)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=f"Numero de questao invalido: {k}.") from exc
        opt = str(v).strip().upper()
        if opt not in VALID_OPTIONS:
            raise HTTPException(status_code=400, detail=f"Alternativa invalida na questao {q_num}. Use A, B, C, D ou E.")
        normalized_answers[q_num] = opt

    if set(normalized_answers.keys()) != set(range(1, ENADE_REQUIRED_QUESTIONS + 1)):
        raise HTTPException(status_code=400, detail="Todas as 30 questoes devem ser respondidas antes do envio.")

    correct_count = 0
    review = []
    for q in exam.questions:
        selected = normalized_answers[q.question_number]
        is_correct = selected == q.correct_option
        if is_correct:
            correct_count += 1
        review.append(
            {
                "question_number": q.question_number,
                "selected_option": selected,
                "correct_option": q.correct_option,
                "is_correct": is_correct,
                "explanation": q.explanation,
            }
        )

    score = (Decimal(correct_count) / Decimal(ENADE_REQUIRED_QUESTIONS) * Decimal("100")).quantize(Decimal("0.01"))
    passed = score >= Decimal(str(exam.passing_score))

    attempt = EnadeAttempt(
        exam_id=exam.id,
        lesson_id=lesson_id,
        user_id=user_id,
        attempt_number=len(previous_attempts) + 1,
        answers_json=json.dumps({str(k): v for k, v in normalized_answers.items()}),
        correct_count=correct_count,
        total_questions=ENADE_REQUIRED_QUESTIONS,
        score=score,
        passed=passed,
    )
    db.add(attempt)
    db.commit()
    db.refresh(attempt)

    return {
        "attempt_id": attempt.id,
        "attempt_number": attempt.attempt_number,
        "attempts_remaining": max(0, exam.max_attempts - attempt.attempt_number),
        "correct_count": correct_count,
        "total_questions": ENADE_REQUIRED_QUESTIONS,
        "score": float(score),
        "passing_score": float(exam.passing_score),
        "passed": passed,
        "submitted_at": attempt.submitted_at,
        "review": review,
    }


@app.get("/lessons/{lesson_id}/exam/status/{user_id}")
def get_enade_status(
    lesson_id: int,
    user_id: str,
    current_user: dict = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if current_user.get("role") != "admin" and user_id != str(current_user["sub"]):
        raise HTTPException(status_code=403, detail="Acesso negado ao historico de outro aluno.")

    exam = db.query(EnadeExam).filter(EnadeExam.lesson_id == lesson_id).first()
    if not exam:
        return {
            "has_exam": False,
            "passed": True,
            "attempts_used": 0,
            "max_attempts": 0,
            "best_score": None,
            "passing_score": None,
        }

    attempts = db.query(EnadeAttempt).filter(EnadeAttempt.exam_id == exam.id, EnadeAttempt.user_id == user_id).all()
    best_score = max((float(a.score) for a in attempts), default=None)
    passed = any(a.passed for a in attempts)
    return {
        "has_exam": True,
        "exam_id": exam.id,
        "title": exam.title,
        "passed": passed,
        "attempts_used": len(attempts),
        "max_attempts": exam.max_attempts,
        "best_score": best_score,
        "passing_score": float(exam.passing_score),
    }
