import logging
import os
import re
from datetime import date, datetime, timedelta
from decimal import Decimal
from uuid import uuid4

import requests
from fastapi import Depends, FastAPI, HTTPException, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jose import JWTError, jwt
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import Column, Date, DateTime, ForeignKey, Integer, Numeric, String, create_engine, text
from sqlalchemy.orm import Session, declarative_base, sessionmaker


logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s - %(message)s",
)
logger = logging.getLogger("payment-service")

DATABASE_URL = os.getenv("DATABASE_URL", "postgresql://payment_user:payment_pass@localhost:5432/payment_db")
JWT_SECRET = os.getenv("JWT_SECRET", "super-secret-jwt-key")
JWT_ALGORITHM = os.getenv("JWT_ALGORITHM", "HS256")
COURSE_SERVICE_URL = os.getenv("COURSE_SERVICE_URL", "http://localhost:8003")
LESSON_SERVICE_URL = os.getenv("LESSON_SERVICE_URL", "http://localhost:8005")
ENROLLMENT_SERVICE_URL = os.getenv("ENROLLMENT_SERVICE_URL", "http://localhost:8004")
USER_SERVICE_URL = os.getenv("USER_SERVICE_URL", "http://localhost:8002")
PAYMENT_PROVIDER = os.getenv("PAYMENT_PROVIDER", "mock").strip().lower()
STRIPE_API_KEY = os.getenv("STRIPE_API_KEY", "").strip()
MERCADOPAGO_ACCESS_TOKEN = os.getenv("MERCADOPAGO_ACCESS_TOKEN", "").strip()
REQUEST_TIMEOUT = 8

engine = create_engine(DATABASE_URL, pool_pre_ping=True)
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)
Base = declarative_base()
security = HTTPBearer()

app = FastAPI(title="payment-service", version="2.0.0", description="Pagamentos por aula com debito semanal e adapter de provedor.")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


class WeeklySettlementBatch(Base):
    __tablename__ = "weekly_settlement_batches"

    id = Column(Integer, primary_key=True, index=True)
    week_start = Column(Date, nullable=False)
    week_end = Column(Date, nullable=False)
    status = Column(String(20), nullable=False, default="completed")
    total_payments = Column(Integer, nullable=False, default=0)
    total_amount = Column(Numeric(12, 2), nullable=False, default=0)
    gateway_provider = Column(String(40), nullable=False, default="mock")
    processed_by = Column(String(50), nullable=False)
    processed_at = Column(DateTime, nullable=False, default=datetime.utcnow)
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)


class Payment(Base):
    __tablename__ = "payments"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(String(50), nullable=False, index=True)
    course_id = Column(Integer, nullable=False, index=True)
    lesson_id = Column(Integer, nullable=True, index=True)
    course_title = Column(String(150), nullable=False)
    lesson_title = Column(String(150), nullable=True)
    amount = Column(Numeric(10, 2), nullable=False, default=0)
    currency = Column(String(10), nullable=False, default="BRL")
    status = Column(String(20), nullable=False, default="scheduled")
    billing_mode = Column(String(20), nullable=False, default="weekly_debit")
    provider = Column(String(50), nullable=False, default="credit_card")
    gateway_provider = Column(String(40), nullable=False, default="mock")
    gateway_status = Column(String(30), nullable=False, default="authorized")
    gateway_transaction_id = Column(String(120), nullable=True)
    card_holder_name = Column(String(150), nullable=True)
    card_brand = Column(String(30), nullable=True)
    card_last_four = Column(String(4), nullable=True)
    external_reference = Column(String(100), nullable=True)
    scheduled_debit_at = Column(DateTime, nullable=True)
    settled_at = Column(DateTime, nullable=True)
    settlement_batch_id = Column(Integer, ForeignKey("weekly_settlement_batches.id"), nullable=True)
    paid_at = Column(DateTime, nullable=False, default=datetime.utcnow)
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)


class PaymentCreate(BaseModel):
    user_id: str = Field(min_length=1, max_length=50)
    course_id: int = Field(gt=0)
    lesson_id: int = Field(gt=0)
    amount: Decimal = Field(default=Decimal("0.00"), ge=0, max_digits=10, decimal_places=2)
    currency: str = Field(default="BRL", min_length=3, max_length=10)
    provider: str = Field(default="credit_card", pattern="^credit_card$")
    billing_mode: str = Field(default="weekly_debit", pattern="^(weekly_debit|immediate)$")
    card_holder_name: str = Field(min_length=3, max_length=150)
    card_number: str = Field(min_length=13, max_length=19)
    expiry_month: int = Field(ge=1, le=12)
    expiry_year: int = Field(ge=2000, le=2100)
    cvv: str = Field(min_length=3, max_length=4)
    payment_method_token: str | None = Field(default=None, max_length=120)
    external_reference: str | None = Field(default=None, max_length=100)


class PaymentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    user_id: str
    course_id: int
    lesson_id: int | None
    course_title: str
    lesson_title: str | None
    amount: Decimal
    currency: str
    status: str
    billing_mode: str
    provider: str
    gateway_provider: str
    gateway_status: str
    gateway_transaction_id: str | None
    card_holder_name: str | None
    card_brand: str | None
    card_last_four: str | None
    external_reference: str | None
    scheduled_debit_at: datetime | None
    settled_at: datetime | None
    settlement_batch_id: int | None
    paid_at: datetime
    created_at: datetime


class WeeklySettlementBatchResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    week_start: date
    week_end: date
    status: str
    total_payments: int
    total_amount: Decimal
    gateway_provider: str
    processed_by: str
    processed_at: datetime
    created_at: datetime


class WeeklySettlementRunRequest(BaseModel):
    force_all: bool = Field(default=False, description="Se true, liquida todos os pagamentos agendados independentemente da data.")
    cutoff_at: datetime | None = Field(default=None)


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


def get_raw_token(credentials: HTTPAuthorizationCredentials = Depends(security)) -> str:
    return credentials.credentials


def is_admin(user: dict) -> bool:
    return user.get("role") == "admin"


def fetch_service_json(url: str, token: str):
    try:
        response = requests.get(url, headers={"Authorization": f"Bearer {token}"}, timeout=REQUEST_TIMEOUT)
    except requests.RequestException as exc:
        raise HTTPException(status_code=503, detail=f"Falha ao acessar dependencia: {url}") from exc

    if response.status_code >= 400:
        detail = response.json().get("detail", "Erro em servico dependente.") if response.headers.get("content-type", "").startswith("application/json") else response.text
        raise HTTPException(status_code=502, detail=detail)
    return response.json()


def touch_user_retention(user_id: str, token: str, reason: str) -> None:
    try:
        response = requests.post(
            f"{USER_SERVICE_URL}/users/retention/touch",
            json={"auth_user_id": user_id, "reason": reason},
            headers={"Authorization": f"Bearer {token}"},
            timeout=REQUEST_TIMEOUT,
        )
        response.raise_for_status()
    except requests.RequestException as exc:
        logger.warning("Nao foi possivel atualizar a persistencia do aluno %s: %s", user_id, exc)


def normalize_digits(value: str) -> str:
    return re.sub(r"\D", "", value or "")


def passes_luhn(card_number: str) -> bool:
    digits = [int(ch) for ch in card_number]
    checksum = 0
    parity = len(digits) % 2
    for idx, digit in enumerate(digits):
        if idx % 2 == parity:
            digit *= 2
            if digit > 9:
                digit -= 9
        checksum += digit
    return checksum % 10 == 0


def infer_card_brand(card_number: str) -> str:
    if card_number.startswith("4"):
        return "visa"
    if re.match(r"^5[1-5]", card_number) or re.match(r"^2(2[2-9]|[3-6]\d|7[01])", card_number):
        return "mastercard"
    if re.match(r"^3[47]", card_number):
        return "amex"
    if re.match(r"^6(?:011|5)", card_number):
        return "discover"
    if re.match(r"^35", card_number):
        return "jcb"
    return "credit_card"


def normalize_amount(value: Decimal) -> Decimal:
    return Decimal(str(value)).quantize(Decimal("0.01"))


def current_release_week(enrolled_at: datetime) -> int:
    days_elapsed = max(0, (datetime.utcnow().date() - enrolled_at.date()).days)
    return (days_elapsed // 7) + 1


def compute_end_of_week_debit(reference: datetime | None = None) -> datetime:
    now = reference or datetime.utcnow()
    days_until_sunday = 6 - now.weekday()
    end_day = (now + timedelta(days=days_until_sunday)).date()
    return datetime(end_day.year, end_day.month, end_day.day, 23, 59, 59)


def validate_card_payload(payload: PaymentCreate) -> tuple[str, str]:
    card_number = normalize_digits(payload.card_number)
    cvv = normalize_digits(payload.cvv)
    if len(card_number) < 13 or len(card_number) > 19:
        raise HTTPException(status_code=400, detail="Numero do cartao invalido.")
    if not passes_luhn(card_number):
        raise HTTPException(status_code=400, detail="Numero do cartao invalido (falha na verificacao Luhn).")
    if len(cvv) not in {3, 4}:
        raise HTTPException(status_code=400, detail="CVV invalido.")

    now = datetime.utcnow()
    if payload.expiry_year < now.year or (payload.expiry_year == now.year and payload.expiry_month < now.month):
        raise HTTPException(status_code=400, detail="Cartao expirado.")

    return infer_card_brand(card_number), card_number[-4:]


class PaymentGatewayAdapter:
    """Adapter desacoplado para provedores reais (Stripe/Mercado Pago) ou sandbox local.
    Nunca persiste PAN completo nem CVV (RN-36)."""

    def __init__(self, provider_name: str):
        self.provider_name = provider_name

    def authorize(
        self,
        *,
        amount: Decimal,
        currency: str,
        external_reference: str,
        capture_immediately: bool,
        payment_method_token: str | None = None,
    ) -> dict:
        if self.provider_name == "stripe" and STRIPE_API_KEY:
            resp = requests.post(
                "https://api.stripe.com/v1/payment_intents",
                auth=(STRIPE_API_KEY, ""),
                data={
                    "amount": int(amount * 100),
                    "currency": currency.lower(),
                    "capture_method": "automatic" if capture_immediately else "manual",
                    "confirm": "true",
                    "payment_method": payment_method_token or "pm_card_visa",
                    "metadata[external_reference]": external_reference,
                },
                timeout=REQUEST_TIMEOUT,
            )
            if resp.status_code >= 400:
                raise HTTPException(status_code=502, detail="Provedor Stripe recusou a autorizacao.")
            data = resp.json()
            return {
                "gateway_provider": "stripe",
                "gateway_transaction_id": data["id"],
                "gateway_status": "settled" if capture_immediately else "authorized",
            }

        if self.provider_name == "mercadopago" and MERCADOPAGO_ACCESS_TOKEN:
            resp = requests.post(
                "https://api.mercadopago.com/v1/payments",
                headers={"Authorization": f"Bearer {MERCADOPAGO_ACCESS_TOKEN}", "X-Idempotency-Key": external_reference},
                json={
                    "transaction_amount": float(amount),
                    "capture": capture_immediately,
                    "token": payment_method_token,
                    "external_reference": external_reference,
                    "installments": 1,
                },
                timeout=REQUEST_TIMEOUT,
            )
            if resp.status_code >= 400:
                raise HTTPException(status_code=502, detail="Provedor Mercado Pago recusou a autorizacao.")
            data = resp.json()
            return {
                "gateway_provider": "mercadopago",
                "gateway_transaction_id": str(data["id"]),
                "gateway_status": "settled" if capture_immediately else "authorized",
            }

        return {
            "gateway_provider": "mock",
            "gateway_transaction_id": f"gw_mock_{uuid4().hex[:16]}",
            "gateway_status": "settled" if capture_immediately else "authorized",
        }

    def capture(self, gateway_transaction_id: str, amount: Decimal) -> str:
        if self.provider_name == "stripe" and STRIPE_API_KEY and not gateway_transaction_id.startswith("gw_mock_"):
            resp = requests.post(
                f"https://api.stripe.com/v1/payment_intents/{gateway_transaction_id}/capture",
                auth=(STRIPE_API_KEY, ""),
                data={"amount_to_capture": int(amount * 100)},
                timeout=REQUEST_TIMEOUT,
            )
            if resp.status_code >= 400:
                raise HTTPException(status_code=502, detail="Falha ao capturar lote no Stripe.")
        elif self.provider_name == "mercadopago" and MERCADOPAGO_ACCESS_TOKEN and not gateway_transaction_id.startswith("gw_mock_"):
            resp = requests.put(
                f"https://api.mercadopago.com/v1/payments/{gateway_transaction_id}",
                headers={"Authorization": f"Bearer {MERCADOPAGO_ACCESS_TOKEN}"},
                json={"capture": True},
                timeout=REQUEST_TIMEOUT,
            )
            if resp.status_code >= 400:
                raise HTTPException(status_code=502, detail="Falha ao capturar lote no Mercado Pago.")
        return "settled"


def run_migrations():
    if engine.dialect.name == "sqlite":
        return

    with engine.begin() as connection:
        connection.execute(text("ALTER TABLE payments ADD COLUMN IF NOT EXISTS lesson_id INTEGER;"))
        connection.execute(text("ALTER TABLE payments ADD COLUMN IF NOT EXISTS lesson_title VARCHAR(150);"))
        connection.execute(text("ALTER TABLE payments ADD COLUMN IF NOT EXISTS billing_mode VARCHAR(20) NOT NULL DEFAULT 'weekly_debit';"))
        connection.execute(text("ALTER TABLE payments ADD COLUMN IF NOT EXISTS gateway_provider VARCHAR(40) NOT NULL DEFAULT 'mock';"))
        connection.execute(text("ALTER TABLE payments ADD COLUMN IF NOT EXISTS gateway_status VARCHAR(30) NOT NULL DEFAULT 'settled';"))
        connection.execute(text("ALTER TABLE payments ADD COLUMN IF NOT EXISTS gateway_transaction_id VARCHAR(120);"))
        connection.execute(text("ALTER TABLE payments ADD COLUMN IF NOT EXISTS card_holder_name VARCHAR(150);"))
        connection.execute(text("ALTER TABLE payments ADD COLUMN IF NOT EXISTS card_brand VARCHAR(30);"))
        connection.execute(text("ALTER TABLE payments ADD COLUMN IF NOT EXISTS card_last_four VARCHAR(4);"))
        connection.execute(text("ALTER TABLE payments ADD COLUMN IF NOT EXISTS scheduled_debit_at TIMESTAMP;"))
        connection.execute(text("ALTER TABLE payments ADD COLUMN IF NOT EXISTS settled_at TIMESTAMP;"))
        connection.execute(text("ALTER TABLE payments ADD COLUMN IF NOT EXISTS settlement_batch_id INTEGER REFERENCES weekly_settlement_batches(id);"))
        connection.execute(text("ALTER TABLE payments ALTER COLUMN provider SET DEFAULT 'credit_card';"))
        connection.execute(text("CREATE INDEX IF NOT EXISTS idx_payments_lesson ON payments(lesson_id);"))
        connection.execute(text("CREATE INDEX IF NOT EXISTS idx_payments_status_scheduled ON payments(status, scheduled_debit_at);"))


@app.on_event("startup")
def on_startup():
    Base.metadata.create_all(bind=engine)
    run_migrations()
    logger.info("payment-service iniciado (provider=%s).", PAYMENT_PROVIDER)


@app.exception_handler(Exception)
async def unhandled_exception_handler(_, exc: Exception):
    logger.exception("Erro inesperado: %s", exc)
    return JSONResponse(status_code=500, content={"detail": "Erro interno no payment-service."})


@app.get("/health")
def health():
    return {"status": "ok", "service": "payment-service", "gateway_provider": PAYMENT_PROVIDER}


@app.post("/payments", response_model=PaymentResponse, status_code=status.HTTP_201_CREATED)
def create_payment(
    payload: PaymentCreate,
    current_user: dict = Depends(get_current_user),
    raw_token: str = Depends(get_raw_token),
    db: Session = Depends(get_db),
):
    if not is_admin(current_user) and payload.user_id != current_user["sub"]:
        raise HTTPException(status_code=403, detail="Voce nao pode registrar pagamento para outro usuario.")

    # Impede autorizacoes duplicadas concorrentes para o mesmo aluno/aula.
    if db.bind.dialect.name == "postgresql":
        db.execute(text("SELECT pg_advisory_xact_lock(:namespace, hashtext(:payment_key))"),
                   {"namespace": 4102, "payment_key": f"{payload.user_id}:{payload.lesson_id}"})
    existing = (
        db.query(Payment)
        .filter(
            Payment.user_id == payload.user_id,
            Payment.lesson_id == payload.lesson_id,
            Payment.status.in_(["paid", "scheduled"]),
        )
        .first()
    )
    if existing:
        raise HTTPException(status_code=409, detail="Ja existe pagamento aprovado ou agendado para esta aula.")

    lesson = fetch_service_json(f"{LESSON_SERVICE_URL}/lessons/{payload.lesson_id}", raw_token)
    course = fetch_service_json(f"{COURSE_SERVICE_URL}/courses/{payload.course_id}", raw_token)
    if lesson["course_id"] != payload.course_id:
        raise HTTPException(status_code=400, detail="A aula informada nao pertence ao curso selecionado.")

    lesson_price = normalize_amount(Decimal(str(lesson["price"])))
    if lesson_price <= Decimal("0.00"):
        raise HTTPException(status_code=400, detail="Aula gratuita nao requer pagamento.")

    enrollments = fetch_service_json(f"{ENROLLMENT_SERVICE_URL}/enrollments/user/{payload.user_id}", raw_token)
    enrollment = next((item for item in enrollments if item["course_id"] == payload.course_id), None)
    if not enrollment:
        raise HTTPException(status_code=404, detail="Matricula nao encontrada para este curso.")

    access_expires_at = datetime.fromisoformat(enrollment["access_expires_at"])
    if datetime.utcnow() > access_expires_at:
        raise HTTPException(status_code=403, detail="Periodo de acesso encerrado para esta matricula.")

    enrolled_at = datetime.fromisoformat(enrollment["enrolled_at"])
    if int(lesson["release_week"]) > current_release_week(enrolled_at):
        raise HTTPException(status_code=400, detail="Esta aula ainda nao foi liberada para pagamento.")

    if payload.amount != lesson_price:
        raise HTTPException(status_code=400, detail=f"Valor da aula deve ser exatamente {lesson_price}.")

    card_brand, card_last_four = validate_card_payload(payload)
    now = datetime.utcnow()
    external_reference = payload.external_reference or f"cc-{payload.user_id}-{payload.lesson_id}-{int(now.timestamp())}"
    is_immediate = payload.billing_mode == "immediate"

    gateway = PaymentGatewayAdapter(PAYMENT_PROVIDER)
    gw_result = gateway.authorize(
        amount=lesson_price,
        currency=payload.currency.upper(),
        external_reference=external_reference,
        capture_immediately=is_immediate,
        payment_method_token=payload.payment_method_token,
    )

    payment = Payment(
        user_id=payload.user_id,
        course_id=payload.course_id,
        lesson_id=payload.lesson_id,
        course_title=course["title"],
        lesson_title=lesson["title"],
        amount=lesson_price,
        currency=payload.currency.upper(),
        status="paid" if is_immediate else "scheduled",
        billing_mode=payload.billing_mode,
        provider=payload.provider,
        gateway_provider=gw_result["gateway_provider"],
        gateway_status=gw_result["gateway_status"],
        gateway_transaction_id=gw_result["gateway_transaction_id"],
        card_holder_name=payload.card_holder_name.strip(),
        card_brand=card_brand,
        card_last_four=card_last_four,
        external_reference=external_reference,
        scheduled_debit_at=None if is_immediate else compute_end_of_week_debit(now),
        settled_at=now if is_immediate else None,
        paid_at=now,
    )
    db.add(payment)
    db.commit()
    db.refresh(payment)
    touch_user_retention(payment.user_id, raw_token, f"pagamento_aula_{payment.lesson_id}")
    logger.info("Pagamento registrado (%s): user=%s curso=%s status=%s", payment.billing_mode, payment.user_id, payment.course_id, payment.status)
    return payment


@app.post("/payments/settlements/weekly/run", status_code=status.HTTP_201_CREATED)
def run_weekly_settlement(
    payload: WeeklySettlementRunRequest = WeeklySettlementRunRequest(),
    current_user: dict = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if not is_admin(current_user):
        raise HTTPException(status_code=403, detail="Apenas administradores podem executar o fechamento semanal.")

    now = datetime.utcnow()
    cutoff = payload.cutoff_at or compute_end_of_week_debit(now)
    query = db.query(Payment).filter(Payment.status == "scheduled")
    if not payload.force_all:
        query = query.filter(Payment.scheduled_debit_at <= cutoff)

    pending = query.order_by(Payment.created_at.asc()).all()
    gateway = PaymentGatewayAdapter(PAYMENT_PROVIDER)

    week_start = (now - timedelta(days=now.weekday())).date()
    week_end = week_start + timedelta(days=6)
    total_amount = sum((Decimal(str(item.amount)) for item in pending), Decimal("0.00"))

    batch = WeeklySettlementBatch(
        week_start=week_start,
        week_end=week_end,
        status="completed",
        total_payments=len(pending),
        total_amount=total_amount,
        gateway_provider=PAYMENT_PROVIDER,
        processed_by=str(current_user["sub"]),
        processed_at=now,
    )
    db.add(batch)
    db.flush()

    for payment in pending:
        gateway.capture(payment.gateway_transaction_id or "", Decimal(str(payment.amount)))
        payment.status = "paid"
        payment.gateway_status = "settled"
        payment.settled_at = now
        payment.paid_at = now
        payment.settlement_batch_id = batch.id

    db.commit()
    db.refresh(batch)
    logger.info("Liquidacao semanal concluida: batch=%s pagamentos=%s total=%s", batch.id, batch.total_payments, batch.total_amount)
    return {
        "batch_id": batch.id,
        "week_start": batch.week_start,
        "week_end": batch.week_end,
        "total_payments": batch.total_payments,
        "total_amount": float(batch.total_amount),
        "gateway_provider": batch.gateway_provider,
        "processed_at": batch.processed_at,
    }


@app.get("/payments/settlements/weekly")
def list_weekly_settlements(
    current_user: dict = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if not is_admin(current_user):
        raise HTTPException(status_code=403, detail="Apenas administradores podem consultar lotes semanais.")

    pending = db.query(Payment).filter(Payment.status == "scheduled").order_by(Payment.scheduled_debit_at.asc()).all()
    batches = db.query(WeeklySettlementBatch).order_by(WeeklySettlementBatch.processed_at.desc()).limit(20).all()
    return {
        "next_settlement_at": compute_end_of_week_debit(),
        "gateway_provider": PAYMENT_PROVIDER,
        "pending_count": len(pending),
        "pending_amount": float(sum((Decimal(str(p.amount)) for p in pending), Decimal("0.00"))),
        "pending_payments": [PaymentResponse.model_validate(p).model_dump() for p in pending],
        "batches": [WeeklySettlementBatchResponse.model_validate(b).model_dump() for b in batches],
    }


@app.get("/payments/{user_id}", response_model=list[PaymentResponse])
def list_payments(
    user_id: str,
    current_user: dict = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if not is_admin(current_user) and user_id != current_user["sub"]:
        raise HTTPException(status_code=403, detail="Voce nao pode visualizar estes pagamentos.")

    payments = db.query(Payment).filter(Payment.user_id == user_id).order_by(Payment.created_at.desc()).all()
    return payments
