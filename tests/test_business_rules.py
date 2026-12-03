import importlib.util
import os
import sys
from datetime import date, datetime, timedelta
from decimal import Decimal
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from jose import jwt

ROOT = Path(__file__).resolve().parent.parent
JWT_SECRET = "super-secret-jwt-key"
JWT_ALG = "HS256"


def make_token(sub: str, role: str = "aluno", email: str = "aluno@teste.com") -> dict[str, str]:
    token = jwt.encode(
        {
            "sub": sub,
            "name": "Usuario Teste",
            "email": email,
            "role": role,
            "exp": datetime.utcnow() + timedelta(hours=2),
        },
        JWT_SECRET,
        algorithm=JWT_ALG,
    )
    return {"Authorization": f"Bearer {token}"}


def load_service_app(service_dir: str, db_name: str, tmp_path: Path):
    db_file = tmp_path / f"test_{db_name}.db"
    os.environ["DATABASE_URL"] = f"sqlite:///{db_file}"
    os.environ["JWT_SECRET"] = JWT_SECRET
    os.environ["PAYMENT_PROVIDER"] = "mock"
    module_path = ROOT / "services" / service_dir / "app" / "main.py"
    spec = importlib.util.spec_from_file_location(f"svc_{db_name}", module_path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[f"svc_{db_name}"] = mod
    spec.loader.exec_module(mod)
    mod.Base.metadata.drop_all(bind=mod.engine)
    mod.Base.metadata.create_all(bind=mod.engine)
    return mod


def test_user_normalized_states_and_cities(tmp_path):
    mod = load_service_app("user-service", "user_norm", tmp_path)
    with TestClient(mod.app) as client:
        headers = make_token("10", "aluno")
        states = client.get("/users/locations/states", headers=headers)
        assert states.status_code == 200
        assert len(states.json()) == 27

        cities_rs = client.get("/users/locations/cities?state_code=RS", headers=headers)
        assert cities_rs.status_code == 200
        assert any(c["name"] == "Porto Alegre" for c in cities_rs.json())

        # Estado invalido deve falhar (RN-06)
        bad = client.post(
            "/users",
            headers=headers,
            json={
                "auth_user_id": "10",
                "cpf": "12345678901",
                "name": "Joao Silva",
                "email": "joao@ead.com",
                "state": "XX",
                "city": "Invalida",
            },
        )
        assert bad.status_code == 400

        # Estado valido cria/vincula cidade normalizada
        ok = client.post(
            "/users",
            headers=headers,
            json={
                "auth_user_id": "10",
                "cpf": "12345678901",
                "name": "Joao Silva",
                "email": "joao@ead.com",
                "state": "RS",
                "city": "Sapucaia do Sul",
            },
        )
        assert ok.status_code == 201
        data = ok.json()
        assert data["state"] == "RS"
        assert data["state_code"] == "RS"
        assert data["state_id"] is not None
        assert data["city_id"] is not None


def test_enrollment_window_groups_and_deadlines(monkeypatch, tmp_path):
    mod = load_service_app("enrollment-service", "enroll_rules", tmp_path)
    valid_start = (date.today() + timedelta(days=14)).isoformat()
    invalid_start = (date.today() + timedelta(days=3)).isoformat()

    def fake_fetch(url: str, token: str):
        if "/users?cpf=" in url:
            cpf = url.split("cpf=")[-1]
            return [{"id": int(cpf[-2:]), "auth_user_id": cpf[-2:], "cpf": cpf}]
        if "/courses/1" in url:
            return {"id": 1, "title": "Engenharia", "start_date": valid_start, "capacity": 200, "is_active": True, "is_deleted": False}
        return {"id": 2, "title": "Fechado", "start_date": invalid_start, "capacity": 200, "is_active": True, "is_deleted": False}

    monkeypatch.setattr(mod, "fetch_service_json", fake_fetch)
    monkeypatch.setattr(mod, "touch_user_retention", lambda *a, **kw: None)

    with TestClient(mod.app) as client:
        # Fora da janela (< 7 dias) rejeitada (RN-12)
        r_bad = client.post("/enrollments", headers=make_token("01"), json={"course_id": 2, "cpf": "11111111101"})
        assert r_bad.status_code == 400

        # 6 alunos: 5 no grupo 1, 6o aluno no grupo 2 (RN-15) + prazos 180/360 dias (RN-16/17)
        for i in range(1, 7):
            resp = client.post("/enrollments", headers=make_token(f"0{i}"), json={"course_id": 1, "cpf": f"1111111110{i}"})
            assert resp.status_code == 201
            body = resp.json()
            assert body["group_number"] == (1 if i <= 5 else 2)
            enrolled_at = datetime.fromisoformat(body["enrolled_at"])
            assert (datetime.fromisoformat(body["final_delivery_deadline"]) - enrolled_at).days == 180
            assert (datetime.fromisoformat(body["access_expires_at"]) - enrolled_at).days == 360

        # Matricula duplicada rejeitada (RN-13)
        dup = client.post("/enrollments", headers=make_token("01"), json={"course_id": 1, "cpf": "11111111101"})
        assert dup.status_code == 409


def test_lesson_enade_30_questions_and_grading(monkeypatch, tmp_path):
    mod = load_service_app("lesson-service", "lesson_enade", tmp_path)
    monkeypatch.setattr(
        mod,
        "fetch_service_json",
        lambda url, token: (
            {"id": 1, "is_deleted": False}
            if url.endswith("/courses/1")
            else (_ for _ in ()).throw(mod.HTTPException(status_code=404, detail="Curso nao encontrado."))
        ),
    )
    with TestClient(mod.app) as client:
        admin_h = make_token("1", "admin")
        aluno_h = make_token("2", "aluno")

        missing_course = client.post(
            "/lessons",
            headers=admin_h,
            json={
                "course_id": 999,
                "title": "Aula orfa",
                "description": "Aula vinculada a um curso que nao existe.",
                "type": "atividade",
                "cards": [{"title": "Introducao", "body": "Conteudo da aula.", "asset_type": "texto"}],
            },
        )
        assert missing_course.status_code == 404

        lesson = client.post(
            "/lessons",
            headers=admin_h,
            json={
                "course_id": 1,
                "title": "Simulado ENADE",
                "description": "Avaliacao oficial com 30 questoes objetivas.",
                "type": "atividade",
                "price": "0.00",
                "cards": [{"title": "Instrucoes", "body": "Leia com atencao.", "asset_type": "texto"}],
            },
        )
        assert lesson.status_code == 201
        lesson_id = lesson.json()["id"]

        # Cria prova com 30 questoes via template (RF-11 / RN-25)
        exam_res = client.post(f"/lessons/{lesson_id}/exam/template", headers=admin_h)
        assert exam_res.status_code == 201
        exam = exam_res.json()
        assert len(exam["questions"]) == 30

        # Aluno nao recebe gabarito
        student_exam = client.get(f"/lessons/{lesson_id}/exam", headers=aluno_h).json()
        assert "correct_option" not in student_exam["questions"][0]

        # Envio incompleto rejeitado
        incomplete = client.post(f"/lessons/{lesson_id}/exam/attempts", headers=aluno_h, json={"answers": {"1": "A"}})
        assert incomplete.status_code == 400

        # Submissao com gabarito correto -> nota 100% e aprovado
        answers = {str(q["question_number"]): q["correct_option"] for q in exam["questions"]}
        attempt = client.post(f"/lessons/{lesson_id}/exam/attempts", headers=aluno_h, json={"answers": answers})
        assert attempt.status_code == 201
        assert attempt.json()["score"] == 100.0
        assert attempt.json()["passed"] is True

        status_res = client.get(f"/lessons/{lesson_id}/exam/status/2", headers=aluno_h)
        assert status_res.status_code == 200
        assert status_res.json()["passed"] is True


def test_payment_luhn_weekly_debit_and_settlement(monkeypatch, tmp_path):
    mod = load_service_app("payment-service", "payment_weekly", tmp_path)
    enrolled_at = (datetime.utcnow() - timedelta(days=10)).isoformat()
    access_exp = (datetime.utcnow() + timedelta(days=300)).isoformat()

    def fake_fetch(url: str, token: str):
        if "/lessons/1" in url:
            return {"id": 1, "course_id": 1, "title": "Aula Paga", "price": "59.90", "release_week": 1}
        if "/courses/1" in url:
            return {"id": 1, "title": "Curso Pro"}
        return [{"course_id": 1, "enrolled_at": enrolled_at, "access_expires_at": access_exp}]

    monkeypatch.setattr(mod, "fetch_service_json", fake_fetch)
    monkeypatch.setattr(mod, "touch_user_retention", lambda *a, **kw: None)

    with TestClient(mod.app) as client:
        aluno_h = make_token("2", "aluno")
        admin_h = make_token("1", "admin")

        # Cartao invalido no Luhn deve falhar (RN-35)
        bad_card = client.post(
            "/payments",
            headers=aluno_h,
            json={
                "user_id": "2",
                "course_id": 1,
                "lesson_id": 1,
                "amount": "59.90",
                "billing_mode": "weekly_debit",
                "card_holder_name": "Aluno Teste",
                "card_number": "4111111111111112",
                "expiry_month": 12,
                "expiry_year": 2099,
                "cvv": "123",
            },
        )
        assert bad_card.status_code == 400

        # Valor divergente ou com mais de duas casas nao pode ser arredondado para o preco.
        base_payment = {"user_id": "2", "course_id": 1, "lesson_id": 1,
                        "billing_mode": "weekly_debit", "card_holder_name": "Aluno Teste",
                        "card_number": "4111111111111111", "expiry_month": 12,
                        "expiry_year": 2099, "cvv": "123"}
        assert client.post("/payments", headers=aluno_h, json={**base_payment, "amount": "59.91"}).status_code == 400
        assert client.post("/payments", headers=aluno_h, json={**base_payment, "amount": "59.901"}).status_code == 422
        assert client.post("/payments", headers=make_token("3"), json={**base_payment, "amount": "59.90"}).status_code == 403

        # Agendamento em debito semanal (RN-37) com cartao Visa valido no Luhn
        pay = client.post(
            "/payments",
            headers=aluno_h,
            json={
                "user_id": "2",
                "course_id": 1,
                "lesson_id": 1,
                "amount": "59.90",
                "billing_mode": "weekly_debit",
                "card_holder_name": "Aluno Teste",
                "card_number": "4111111111111111",
                "expiry_month": 12,
                "expiry_year": 2099,
                "cvv": "123",
            },
        )
        assert pay.status_code == 201
        assert pay.json()["status"] == "scheduled"
        assert pay.json()["card_last_four"] == "1111"
        assert pay.json()["scheduled_debit_at"] is not None

        # Duplicidade bloqueada (RN-32)
        dup = client.post(
            "/payments",
            headers=aluno_h,
            json={
                "user_id": "2",
                "course_id": 1,
                "lesson_id": 1,
                "amount": "59.90",
                "billing_mode": "weekly_debit",
                "card_holder_name": "Aluno Teste",
                "card_number": "4111111111111111",
                "expiry_month": 12,
                "expiry_year": 2099,
                "cvv": "123",
            },
        )
        assert dup.status_code == 409

        # Liquidacao semanal pelo admin
        batch = client.post("/payments/settlements/weekly/run", headers=admin_h, json={"force_all": True})
        assert batch.status_code == 201
        assert batch.json()["total_payments"] == 1
        assert Decimal(str(batch.json()["total_amount"])) == Decimal("59.90")

        # Pagamento agora consta como liquidado (paid)
        listed = client.get("/payments/2", headers=aluno_h).json()
        assert listed[0]["status"] == "paid"
        assert listed[0]["settled_at"] is not None


def test_progress_enforces_sequence_enade_and_weekly_payment(monkeypatch, tmp_path):
    mod = load_service_app("progress-service", "progress_rules", tmp_path)
    enrolled_at = (datetime.utcnow() - timedelta(days=21)).isoformat()
    access_exp = (datetime.utcnow() + timedelta(days=300)).isoformat()
    exam_passed = {"value": False}

    def fake_fetch(url: str, token: str):
        if "/enrollments/user/" in url:
            return [{"course_id": 1, "course_title": "Curso", "enrolled_at": enrolled_at, "access_expires_at": access_exp}]
        if "/lessons/course/1" in url:
            return [
                {"id": 1, "course_id": 1, "title": "Aula 1 ENADE", "order_index": 1, "release_week": 1, "price": "0.00", "has_exam": True},
                {"id": 2, "course_id": 1, "title": "Aula 2 Paga", "order_index": 2, "release_week": 2, "price": "40.00", "has_exam": False},
            ]
        if "/exam/status/" in url:
            return {"has_exam": True, "passed": exam_passed["value"], "passing_score": 60.0}
        if "/payments/" in url:
            return [{"lesson_id": 2, "status": "scheduled"}]
        raise AssertionError(f"URL inesperada: {url}")

    monkeypatch.setattr(mod, "fetch_service_json", fake_fetch)
    monkeypatch.setattr(mod, "touch_user_retention", lambda *a, **kw: None)

    with TestClient(mod.app) as client:
        aluno_h = make_token("2", "aluno")

        # Sem aprovacao no ENADE, conclusao e bloqueada
        r_exam_fail = client.post("/progress", headers=aluno_h, json={"user_id": "2", "course_id": 1, "lesson_id": 1})
        assert r_exam_fail.status_code == 400

        # Apos aprovacao no ENADE, conclui aula 1
        exam_passed["value"] = True
        r_ok1 = client.post("/progress", headers=aluno_h, json={"user_id": "2", "course_id": 1, "lesson_id": 1})
        assert r_ok1.status_code == 201

        # Aula 2 paga com pagamento agendado (scheduled) permite conclusao
        r_ok2 = client.post("/progress", headers=aluno_h, json={"user_id": "2", "course_id": 1, "lesson_id": 2})
        assert r_ok2.status_code == 201


def test_profile_identity_and_ownership(tmp_path):
    mod = load_service_app("user-service", "identity_rules", tmp_path)
    with TestClient(mod.app) as client:
        admin = make_token("99", "admin")
        first = {"auth_user_id": "1", "cpf": "123.456.789-01", "name": "Aluno Um",
                 "email": "ALUNO@TESTE.COM", "state": "São Paulo", "city": "São Paulo"}
        created = client.post("/users", headers=make_token("1"), json=first)
        assert created.status_code == 201, created.text
        data = created.json()
        assert data["cpf"] == "12345678901"
        assert data["email"] == "aluno@teste.com"
        assert data["state_code"] == "SP"
        lookup = client.get("/users?cpf=123.456.789-01", headers=admin)
        assert lookup.json()[0]["id"] == data["id"]
        dup = client.post("/users", headers=admin, json={**first, "auth_user_id": "2", "cpf": "12345678901", "email": "outro@teste.com"})
        assert dup.status_code == 409
        dup_email = client.post("/users", headers=admin, json={**first, "auth_user_id": "2", "cpf": "12345678902", "email": "aluno@teste.com"})
        assert dup_email.status_code == 409
        second = client.post("/users", headers=admin, json={**first, "auth_user_id": "2", "cpf": "12345678902", "email": "outro@teste.com", "city": " sao   paulo "})
        assert second.status_code == 201
        assert second.json()["city_id"] == data["city_id"]
        assert client.put(f"/users/{data['id']}", headers=make_token("2"), json={"name": "Outro Nome"}).status_code == 403
        assert client.put(f"/users/{data['id']}", headers=make_token("1"), json={"cpf": None}).status_code == 422
        assert client.put(f"/users/{data['id']}", headers=make_token("1"), json={"email": "outro@teste.com"}).status_code == 409
        assert client.put(f"/users/{data['id']}", headers=make_token("1"), json={"name": "Novo Nome"}).status_code == 200


def test_course_dates_capacity_and_price(tmp_path):
    mod = load_service_app("course-service", "course_validation", tmp_path)
    with TestClient(mod.app) as client:
        admin = make_token("99", "admin")
        data = {"title": "Curso Teste", "description": "Descricao completa", "cohort_name": "Turma 1",
                "start_date": "2030-04-01", "end_date": "2030-05-01", "capacity": 200, "price": "25.00"}
        assert client.post("/courses", headers=admin, json={**data, "end_date": "2030-04-01"}).status_code == 422
        assert client.post("/courses", headers=admin, json={**data, "capacity": 201}).status_code == 422
        assert client.post("/courses", headers=admin, json={**data, "price": "0", "is_paid": True}).status_code == 400
        created = client.post("/courses", headers=admin, json=data)
        assert created.status_code == 201, created.text
        assert created.json()["is_paid"] is True
        path = f"/courses/{created.json()['id']}"
        assert client.put(path, headers=admin, json={"start_date": "2030-06-01"}).status_code == 400
        assert client.put(path, headers=admin, json={"end_date": None}).status_code == 422
        free = client.put(path, headers=admin, json={"price": "0.00"})
        assert free.status_code == 200
        assert free.json()["is_paid"] is False


def test_enrollment_capacity_and_formatted_cpf(monkeypatch, tmp_path):
    mod = load_service_app("enrollment-service", "enroll_capacity", tmp_path)
    def fake_fetch(url, token):
        if "/users?cpf=" in url:
            cpf = url.split("cpf=")[1]
            assert len(cpf) == 11 and cpf.isdigit()
            return [{"id": int(cpf[-2:]), "auth_user_id": cpf[-2:], "cpf": cpf}]
        return {"id": 1, "title": "Turma", "start_date": (date.today() + timedelta(days=14)).isoformat(), "capacity": 1, "is_active": True}
    monkeypatch.setattr(mod, "fetch_service_json", fake_fetch)
    monkeypatch.setattr(mod, "touch_user_retention", lambda *a, **kw: None)
    with TestClient(mod.app) as client:
        assert client.post("/enrollments", headers=make_token("02"), json={"course_id": 1, "cpf": "111.111.111-01"}).status_code == 403
        first = client.post("/enrollments", headers=make_token("01"), json={"course_id": 1, "cpf": "111.111.111-01"})
        assert first.status_code == 201
        assert first.json()["cpf"] == "11111111101"
        assert client.post("/enrollments", headers=make_token("01"), json={"course_id": 1, "cpf": "11111111101"}).status_code == 409
        assert client.post("/enrollments", headers=make_token("02"), json={"course_id": 1, "cpf": "11111111102"}).status_code == 400
