import json
import os
import sys
from urllib.error import HTTPError
from urllib.request import Request, urlopen


API_URL = os.getenv("EAD_API_URL", "http://localhost:8080").rstrip("/")
ADMIN_NAME = os.getenv("EAD_ADMIN_NAME", "Administrador Demo")
ADMIN_EMAIL = os.getenv("EAD_ADMIN_EMAIL")
ADMIN_PASSWORD = os.getenv("EAD_ADMIN_PASSWORD")
ADMIN_CODE = os.getenv("EAD_ADMIN_CODE")

COURSES = [
    {
        "title": "Fundamentos de Engenharia de Software",
        "description": "Curso introdutorio com fundamentos de requisitos, arquitetura, testes e entrega continua.",
        "category": "Tecnologia",
        "cohort_name": "2027.1",
        "start_date": "2027-01-15",
        "end_date": "2027-06-30",
        "capacity": 120,
        "price": 49.90,
        "is_paid": True,
        "is_active": True,
        "lessons": [
            {
                "title": "Introducao a Engenharia de Software",
                "description": "Visao geral da disciplina, responsabilidades do engenheiro e ciclo de vida do software.",
                "type": "video",
                "order_index": 1,
                "price": 49.90,
                "cards": [
                    {
                        "title": "Objetivos da aula",
                        "body": "Nesta aula voce vai compreender o ciclo de vida de software e os papeis da engenharia.",
                        "asset_type": "texto",
                    }
                ],
            },
            {
                "title": "Requisitos e Historias de Usuario",
                "description": "Pratica de levantamento, priorizacao e documentacao de requisitos funcionais e nao funcionais.",
                "type": "video",
                "order_index": 2,
                "price": 49.90,
                "cards": [
                    {
                        "title": "Atividade guiada",
                        "body": "Escreva tres historias de usuario com criterios de aceitacao para um aplicativo de tarefas.",
                        "asset_type": "texto",
                    }
                ],
            },
        ],
    },
    {
        "title": "Introducao a Dados e Inteligencia Artificial",
        "description": "Curso gratuito com fundamentos de analise de dados, aprendizado de maquina e uso responsavel de IA.",
        "category": "Dados",
        "cohort_name": "2027.1",
        "start_date": "2027-03-01",
        "end_date": "2027-08-31",
        "capacity": 80,
        "price": 0,
        "is_paid": False,
        "is_active": True,
        "lessons": [
            {
                "title": "Fundamentos de Dados",
                "description": "Tipos de dados, qualidade, governanca e principais etapas de um projeto analitico.",
                "type": "video",
                "order_index": 1,
                "price": 0,
                "cards": [
                    {
                        "title": "Panorama da area",
                        "body": "Dados organizados permitem formular perguntas, validar hipoteses e tomar decisoes.",
                        "asset_type": "texto",
                    }
                ],
            },
            {
                "title": "Introducao ao Aprendizado de Maquina",
                "description": "Conceitos de treino, teste, sobreajuste e avaliacao inicial de modelos preditivos.",
                "type": "video",
                "order_index": 2,
                "price": 0,
                "cards": [
                    {
                        "title": "Exercicio de classificacao",
                        "body": "Identifique variaveis de entrada, variavel alvo e uma metrica adequada para o problema.",
                        "asset_type": "texto",
                    }
                ],
            },
        ],
    },
]


def request(method: str, path: str, payload=None, token: str | None = None):
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    body = json.dumps(payload).encode() if payload is not None else None
    req = Request(f"{API_URL}{path}", data=body, headers=headers, method=method)
    try:
        with urlopen(req, timeout=30) as response:
            content = response.read()
            return response.status, json.loads(content) if content else None
    except HTTPError as exc:
        content = exc.read()
        detail = json.loads(content) if content else {}
        return exc.code, detail


def required_environment():
    missing = [
        name
        for name, value in (
            ("EAD_ADMIN_EMAIL", ADMIN_EMAIL),
            ("EAD_ADMIN_PASSWORD", ADMIN_PASSWORD),
            ("EAD_ADMIN_CODE", ADMIN_CODE),
        )
        if not value
    ]
    if missing:
        raise RuntimeError(f"Configure as variaveis obrigatorias: {', '.join(missing)}.")


def authenticate_admin() -> str:
    status, body = request(
        "POST",
        "/auth/register",
        {
            "name": ADMIN_NAME,
            "email": ADMIN_EMAIL,
            "password": ADMIN_PASSWORD,
            "role": "admin",
            "admin_code": ADMIN_CODE,
        },
    )
    if status not in {201, 409}:
        raise RuntimeError(f"Falha ao registrar administrador ({status}): {body}")

    status, body = request(
        "POST",
        "/auth/login",
        {"email": ADMIN_EMAIL, "password": ADMIN_PASSWORD},
    )
    if status != 200:
        raise RuntimeError(f"Falha ao autenticar administrador ({status}): {body}")
    if body["user"]["role"] != "admin":
        raise RuntimeError("A conta informada nao possui perfil administrador.")
    return body["access_token"]


def main():
    required_environment()
    token = authenticate_admin()
    status, courses = request("GET", "/courses", token=token)
    if status != 200:
        raise RuntimeError(f"Falha ao consultar cursos ({status}): {courses}")

    by_title = {course["title"]: course for course in courses}
    for definition in COURSES:
        lesson_definitions = definition["lessons"]
        course_payload = {key: value for key, value in definition.items() if key != "lessons"}
        course = by_title.get(course_payload["title"])
        if course is None:
            status, course = request("POST", "/courses", course_payload, token)
            if status != 201:
                raise RuntimeError(
                    f"Falha ao criar curso {course_payload['title']} ({status}): {course}"
                )
            by_title[course["title"]] = course
            print(f"Criado curso #{course['id']}: {course['title']}")
        else:
            print(f"Curso existente #{course['id']}: {course['title']}")

        status, lessons = request("GET", f"/lessons/course/{course['id']}", token=token)
        if status != 200:
            raise RuntimeError(f"Falha ao consultar aulas ({status}): {lessons}")
        existing_orders = {lesson["order_index"] for lesson in lessons}
        for lesson_definition in lesson_definitions:
            if lesson_definition["order_index"] in existing_orders:
                print(
                    f"  Aula existente na ordem {lesson_definition['order_index']} "
                    f"do curso #{course['id']}"
                )
                continue
            payload = {**lesson_definition, "course_id": course["id"]}
            status, lesson = request("POST", "/lessons", payload, token)
            if status != 201:
                raise RuntimeError(
                    f"Falha ao criar aula {lesson_definition['title']} ({status}): {lesson}"
                )
            print(f"  Criada aula #{lesson['id']}: {lesson['title']}")


if __name__ == "__main__":
    try:
        main()
    except (RuntimeError, OSError) as exc:
        print(f"Erro: {exc}", file=sys.stderr)
        raise SystemExit(1) from exc
