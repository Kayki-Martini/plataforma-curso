# Plataforma EAD em Microservicos - Documentacao Tecnica e Funcional

Data de referencia: 03/12/2026 (Revisao do escopo M5)

## 1. Visao geral

Este projeto implementa uma plataforma EAD com frontend React, API Gateway Nginx, sete microservicos FastAPI e bancos PostgreSQL isolados por servico.

O sistema cobre o fluxo principal de uma operacao EAD:

- Cadastro e autenticacao de usuarios.
- Cadastro de perfil de aluno por CPF.
- Catalogo de cursos e turmas.
- Matricula por CPF dentro de janela operacional.
- Criacao de aulas em cards multimidia.
- Liberacao semanal e sequencial das aulas.
- Conclusao de aula com progresso por aluno.
- Pagamento por aula paga no cartao de credito.
- Visao administrativa de progresso da turma.

### Requisitos funcionais

| ID | Requisito | Status |
| --- | --- | --- |
| RF-01 | Registrar e autenticar usuarios, com perfis `admin` e `aluno`. | Implementado |
| RF-02 | Manter perfil de aluno com CPF unico e dados de contato e escolaridade. | Implementado |
| RF-03 | Consultar cursos e permitir que administradores gerenciem cursos e turmas. | Implementado |
| RF-04 | Matricular por CPF somente na janela permitida, respeitando capacidade, grupos e prazos. | Implementado |
| RF-05 | Criar aulas multimidia em sequencia, com limite de 40 aulas por curso. | Implementado |
| RF-06 | Liberar aulas semanalmente e exigir conclusao em ordem sequencial. | Implementado |
| RF-07 | Registrar conclusao e disponibilizar percentual de progresso e proxima aula. | Implementado |
| RF-08 | Cobrar aulas pagas antes de registrar a conclusao e evitar cobranca duplicada. | Implementado (validacao Luhn + adapter mock/Stripe/Mercado Pago) |
| RF-09 | Exibir progresso individual ao aluno e progresso da turma ao administrador. | Implementado |
| RF-10 | Aplicar prazo de entrega de 180 dias e acesso por 360 dias apos matricula. | Implementado |
| RF-11 | Disponibilizar atividade avaliativa com 30 questoes objetivas no padrao ENADE. | Implementado |
| RF-12 | Efetuar debito financeiro no final da semana. | Implementado (agendamento weekly_debit + liquidacao em lote) |

### Requisitos nao funcionais

| ID | Requisito | Estado observado |
| --- | --- | --- |
| RNF-01 Seguranca | Proteger rotas com JWT e roles; armazenar senhas com hash. | Implementado. Para producao, substituir segredos padrao, usar HTTPS e revisar armazenamento do token no navegador. |
| RNF-02 Privacidade | Limitar dados de cartao armazenados e controlar acesso a dados pessoais. | O sistema nao persiste numero completo do cartao nem CVV. Politica de privacidade, retencao e conformidade legal devem ser definidas para producao. |
| RNF-03 Persistencia | Manter dados em bancos relacionais e arquivos enviados em volumes persistentes. | Volumes Docker configurados; estrategia de backup e restauracao nao documentada. |
| RNF-04 Implantacao | Facilitar execucao consistente em ambiente local e entrega continua. | Docker Compose configura a stack; GitHub Actions valida e publica nove imagens no GHCR. |
| RNF-05 Interoperabilidade | Integrar componentes por interfaces HTTP e formatos padronizados. | APIs REST/JSON; FastAPI disponibiliza documentacao OpenAPI/Swagger por servico. |
| RNF-06 Manutenibilidade | Isolar responsabilidades e persistencia por dominio. | Sete microservicos e bancos separados; integridade entre servicos e logica, sem chaves estrangeiras entre bancos. |
| RNF-07 Disponibilidade | Expor verificacao de saude e permitir reinicio de containers. | Rotas de health check e politica `restart` existem; alta disponibilidade e SLA nao estao definidos. |
| RNF-08 Observabilidade | Facilitar diagnostico operacional. | Ha logs basicos e health checks; metricas, tracing e centralizacao de logs nao estao configurados. |
| RNF-09 Desempenho | Suportar a capacidade de negocio declarada. | Limite de 200 alunos por turma; nao ha metas de latencia ou testes de carga documentados. |

## 2. Stack

| Camada | Tecnologia |
| --- | --- |
| Frontend | React 18, Vite, Tailwind CSS |
| Gateway | Nginx 1.27 Alpine |
| Backend | FastAPI, Pydantic, SQLAlchemy |
| Autenticacao | JWT HS256, python-jose, passlib/bcrypt |
| Banco de dados | PostgreSQL 16, um banco por servico |
| Orquestracao | Docker Compose |
| CI/CD | GitHub Actions e GitHub Container Registry |
| Documentacao gerada | Markdown + PDF com ReportLab |

## 3. Arquitetura

```mermaid
flowchart LR
    Browser[Usuario no navegador] --> Frontend[frontend: React/Vite]
    Frontend --> Gateway[gateway: Nginx :8080]
    Gateway --> Auth[auth-service :8001]
    Gateway --> Users[user-service :8002]
    Gateway --> Courses[course-service :8003]
    Gateway --> Enroll[enrollment-service :8004]
    Gateway --> Lessons[lesson-service :8005]
    Gateway --> Progress[progress-service :8006]
    Gateway --> Payments[payment-service :8007]

    Auth --> AuthDB[(auth-db)]
    Users --> UserDB[(user-db)]
    Courses --> CourseDB[(course-db)]
    Enroll --> EnrollDB[(enrollment-db)]
    Lessons --> LessonDB[(lesson-db)]
    Progress --> ProgressDB[(progress-db)]
    Payments --> PaymentDB[(payment-db)]

    Enroll -. consulta .-> Users
    Enroll -. consulta .-> Courses
    Lessons -. valida curso .-> Courses
    Progress -. consulta .-> Enroll
    Progress -. consulta .-> Lessons
    Progress -. consulta/pagamento .-> Payments
    Progress -. consulta .-> Users
    Payments -. valida .-> Courses
    Payments -. valida .-> Lessons
    Payments -. valida .-> Enroll
```

## 4. Organizacao do repositorio

```text
.github/workflows/
  ci.yml
  cd.yml
gateway/
  Dockerfile
  nginx.conf
frontend/
  src/App.jsx
  package.json
services/
  auth-service/
  user-service/
  course-service/
  enrollment-service/
  lesson-service/
  progress-service/
  payment-service/
docs/
  SISTEMA_EAD_DOCUMENTACAO.md
  SISTEMA_EAD_DOCUMENTACAO.pdf
docker-compose.yml
docker-compose.production.yml
scripts/
  seed_examples.py
README.md
```

## 5. Portas e roteamento

| Componente | Porta externa | Porta interna | Rotas gateway |
| --- | ---: | ---: | --- |
| frontend | 3000 | 80 | N/A |
| gateway | 8080 | 80 | `/auth`, `/users`, `/courses`, `/enrollments`, `/lessons`, `/progress`, `/payments` |
| auth-service | 8001 | 8000 | `/auth/*` |
| user-service | 8002 | 8000 | `/users/*` |
| course-service | 8003 | 8000 | `/courses/*` |
| enrollment-service | 8004 | 8000 | `/enrollments/*` |
| lesson-service | 8005 | 8000 | `/lessons/*` |
| progress-service | 8006 | 8000 | `/progress/*` |
| payment-service | 8007 | 8000 | `/payments/*` |

## 6. Servicos

### 6.1 auth-service

Responsavel por registro, login, JWT e roles.

Endpoints:

| Metodo | Rota | Descricao |
| --- | --- | --- |
| GET | `/health` | Saude do servico |
| POST | `/auth/register` | Cria usuario `aluno` ou `admin` |
| POST | `/auth/login` | Autentica e retorna JWT |
| GET | `/auth/me` | Retorna usuario autenticado |

Regras:

- Roles permitidas: `admin`, `aluno`.
- Registro de admin exige `ADMIN_REGISTRATION_CODE`.
- JWT contem `sub`, `name`, `email`, `role` e `exp`.

Tabela principal: `users`.

### 6.2 user-service

Responsavel pelo perfil do aluno.

Endpoints:

| Metodo | Rota | Descricao |
| --- | --- | --- |
| GET | `/health` | Saude do servico |
| GET | `/users` | Lista alunos; filtros por `cpf` e `auth_user_id` |
| POST | `/users` | Cria perfil do aluno |
| PUT | `/users/{user_id}` | Atualiza perfil |
| DELETE | `/users/{user_id}` | Remove perfil |

Campos do perfil:

- `auth_user_id`
- `cpf`
- `name`
- `email`
- `whatsapp`
- `telegram`
- `city`
- `state`
- `education_level`

Regras:

- CPF unico, armazenado com 11 digitos, aceitando entrada com ou sem mascara. A migracao 0002 normaliza registros legados e interrompe se detectar conflitos.
- E-mail unico no perfil, normalizado em minusculas, sem espacos externos e com formato validado.
- Usuario comum so cria/edita o proprio perfil. Campos obrigatorios nao aceitam nulo na atualizacao. Cidades e estados sao comparados sem diferenca de caixa, acentos e espacos repetidos.
- Admin pode listar e editar outros perfis.
- O campo `education_level` foi adicionado com default `medio`.

Tabela principal: `students`.

### 6.3 course-service

Responsavel por catalogo, turmas e janela calculada de matricula.

Endpoints:

| Metodo | Rota | Descricao |
| --- | --- | --- |
| GET | `/health` | Saude do servico |
| GET | `/courses` | Lista cursos |
| GET | `/courses/{course_id}` | Detalha curso |
| POST | `/courses` | Cria curso; admin |
| PUT | `/courses/{course_id}` | Atualiza curso; admin |
| DELETE | `/courses/{course_id}` | Remove curso do catálogo; admin |

Campos principais:

- `title`
- `description`
- `category`
- `cohort_name`
- `start_date`
- `end_date`
- `capacity`
- `price`
- `is_paid`
- `is_active`

Regras:

- Capacidade maxima de 200 alunos.
- `end_date` deve ser posterior a `start_date`.
- `is_paid` e derivado de `price > 0`, quando nao informado. Curso pago exige preco positivo; curso gratuito tem preco zero. Valores monetarios aceitam ate duas casas decimais.
- Resposta inclui `enrollment_window_open` e `enrollment_window_close`, calculadas como 5 e 1 semanas antes do inicio.

Tabela principal: `courses`.

### 6.4 enrollment-service

Responsavel por matriculas por CPF.

Endpoints:

| Metodo | Rota | Descricao |
| --- | --- | --- |
| GET | `/health` | Saude do servico |
| POST | `/enrollments` | Cria matricula |
| GET | `/enrollments/user/{user_id}` | Lista matriculas de um usuario |
| GET | `/enrollments/course/{course_id}` | Lista matriculas da turma; admin |

Regras:

- A matricula usa CPF para localizar o aluno no `user-service`.
- Usuario comum so pode se matricular no proprio CPF.
- Matricula permitida somente entre 5 e 1 semanas antes do inicio do curso.
- Um aluno nao pode se matricular duas vezes no mesmo curso.
- Respeita capacidade maxima do curso. No PostgreSQL, a criacao de matriculas e serializada por curso para proteger a lotacao e os grupos contra concorrencia.
- Grupos automaticos de ate 5 alunos: `group_number = floor(current_count / 5) + 1`.
- Prazo de entrega final: 180 dias apos matricula.
- Persistencia de acesso: 360 dias apos matricula.
- Cursos pagos nao exigem pagamento na matricula; a cobranca ocorre na conclusao das aulas pagas.

Tabela principal: `enrollments`.

### 6.5 lesson-service

Responsavel por curriculo, aulas e cards.

Endpoints:

| Metodo | Rota | Descricao |
| --- | --- | --- |
| GET | `/health` | Saude do servico |
| GET | `/lessons/course/{course_id}` | Lista aulas de um curso |
| GET | `/lessons/{lesson_id}` | Detalha aula |
| POST | `/lessons` | Cria aula; admin |

Tipos de aula:

| Tipo | Duracao |
| --- | ---: |
| `video` | 30 min |
| `texto` | 30 min |
| `atividade` | 60 min |

Cards suportados:

- `texto`
- `imagem`
- `video`
- `pdf`
- `link`
- `embed`

Regras:

- Cada curso pode ter no maximo 40 aulas.
- `order_index` e unico por curso.
- Antes da criacao, o curso e consultado no `course-service`; cursos inexistentes ou removidos sao rejeitados.
- `release_week` segue a ordem da aula.
- Aulas pagas usam o campo `price`.
- Cards ficam serializados em `cards_json`.
- O servico possui migracao para `cards_json` e `price` em bancos antigos.

Tabela principal: `lessons`.

### 6.6 progress-service

Responsavel por progresso, sequencia, liberacao semanal e consulta administrativa da turma.

Endpoints:

| Metodo | Rota | Descricao |
| --- | --- | --- |
| GET | `/health` | Saude do servico |
| POST | `/progress` | Marca aula como concluida |
| GET | `/progress/{user_id}` | Lista progresso por curso do usuario |
| GET | `/progress/course/{course_id}/students` | Lista progresso dos alunos da turma; admin |

Regras:

- Usuario comum so marca progresso para si mesmo.
- A matricula precisa existir.
- Acesso nao pode estar expirado.
- A aula precisa existir no curso informado.
- A aula precisa estar liberada pela semana da matricula.
- A ordem das aulas precisa ser respeitada.
- Se a aula tiver preco maior que zero e ainda nao houver pagamento aprovado, o payload precisa conter dados de pagamento.
- Quando necessario, o servico chama `payment-service` e so registra o progresso se o pagamento for aceito.

Tabela principal: `progress_entries`.

### 6.7 payment-service

Responsavel por registrar pagamento por aula.

Endpoints:

| Metodo | Rota | Descricao |
| --- | --- | --- |
| GET | `/health` | Saude do servico |
| POST | `/payments` | Registra pagamento de uma aula |
| GET | `/payments/{user_id}` | Lista pagamentos de um usuario |

Payload de pagamento:

- `user_id`
- `course_id`
- `lesson_id`
- `amount`
- `currency`
- `provider = credit_card`
- `card_holder_name`
- `card_number`
- `expiry_month`
- `expiry_year`
- `cvv`
- `external_reference`

Dados persistidos:

- Valor, status, curso e aula.
- Nome no cartao.
- Bandeira inferida.
- Ultimos quatro digitos.
- Referencia externa.

Observacao de seguranca: o numero completo do cartao e o CVV sao usados somente para validacao simples em memoria e nao sao persistidos.

Regras:

- Usuario comum so paga a propria aula.
- Um pagamento aprovado por aula e usuario impede duplicidade.
- A aula deve pertencer ao curso informado.
- A aula precisa ter preco maior que zero.
- A matricula precisa existir.
- O periodo de acesso nao pode estar expirado.
- A aula precisa estar liberada.
- O valor pago precisa ser exatamente igual ao preco da aula, sem arredondamento de valores com mais de duas casas decimais. Autorizacoes concorrentes para o mesmo aluno/aula sao serializadas no PostgreSQL.
- Cartao expirado, numero invalido ou CVV invalido retornam erro.

Tabela principal: `payments`.

## 7. Modelo de dados

```mermaid
erDiagram
    USERS {
        int id PK
        string name
        string email UK
        string hashed_password
        string role
        datetime created_at
    }

    STUDENTS {
        int id PK
        string auth_user_id UK
        string cpf UK
        string name
        string email UK
        string whatsapp
        string telegram
        string city
        string state
        string education_level
    }

    COURSES {
        int id PK
        string title
        string cohort_name
        date start_date
        date end_date
        int capacity
        decimal price
        bool is_paid
    }

    ENROLLMENTS {
        int id PK
        string user_id
        int student_id
        int course_id
        string cpf
        int group_number
        datetime final_delivery_deadline
        datetime access_expires_at
    }

    LESSONS {
        int id PK
        int course_id
        string title
        string type
        int order_index
        int release_week
        int duration_minutes
        decimal price
        text cards_json
    }

    PROGRESS_ENTRIES {
        int id PK
        string user_id
        int course_id
        int lesson_id
        datetime completed_at
    }

    PAYMENTS {
        int id PK
        string user_id
        int course_id
        int lesson_id
        decimal amount
        string status
        string provider
        string card_brand
        string card_last_four
    }

    USERS ||--o| STUDENTS : auth_user_id
    STUDENTS ||--o{ ENROLLMENTS : student_id
    COURSES ||--o{ ENROLLMENTS : course_id
    COURSES ||--o{ LESSONS : course_id
    LESSONS ||--o{ PROGRESS_ENTRIES : lesson_id
    LESSONS ||--o{ PAYMENTS : lesson_id
```

Observacao: por isolamento de microservicos, as relacoes acima sao logicas. Nao ha foreign keys entre bancos diferentes.

## 8. Fluxos principais

### 8.1 Registro, perfil e matricula

```mermaid
sequenceDiagram
    participant U as Usuario
    participant F as Frontend
    participant A as auth-service
    participant S as user-service
    participant E as enrollment-service
    participant C as course-service

    U->>F: Cria conta ou login
    F->>A: POST /auth/register ou /auth/login
    A-->>F: JWT
    U->>F: Completa perfil com CPF
    F->>S: POST/PUT /users
    U->>F: Solicita matricula
    F->>E: POST /enrollments
    E->>S: GET /users?cpf=...
    E->>C: GET /courses/{id}
    E-->>F: Matricula criada com grupo e prazos
```

### 8.2 Conclusao de aula gratuita

```mermaid
sequenceDiagram
    participant U as Aluno
    participant F as Frontend
    participant P as progress-service
    participant E as enrollment-service
    participant L as lesson-service

    U->>F: Marca aula gratuita como concluida
    F->>P: POST /progress
    P->>E: GET /enrollments/user/{user_id}
    P->>L: GET /lessons/course/{course_id}
    P-->>F: Progresso registrado
```

### 8.3 Conclusao de aula paga

```mermaid
sequenceDiagram
    participant U as Aluno
    participant F as Frontend
    participant P as progress-service
    participant Pay as payment-service
    participant E as enrollment-service
    participant L as lesson-service
    participant C as course-service

    U->>F: Informa cartao e conclui aula paga
    F->>P: POST /progress com payment
    P->>E: Valida matricula e acesso
    P->>L: Valida aula, ordem e preco
    P->>Pay: POST /payments
    Pay->>L: GET /lessons/{lesson_id}
    Pay->>C: GET /courses/{course_id}
    Pay->>E: GET /enrollments/user/{user_id}
    Pay-->>P: Pagamento aprovado
    P-->>F: Progresso registrado
```

### 8.4 Painel admin de progresso

```mermaid
sequenceDiagram
    participant Admin
    participant F as Frontend
    participant P as progress-service
    participant E as enrollment-service
    participant L as lesson-service
    participant S as user-service

    Admin->>F: Seleciona turma
    F->>P: GET /progress/course/{course_id}/students
    P->>E: GET /enrollments/course/{course_id}
    P->>L: GET /lessons/course/{course_id}
    P->>S: GET /users
    P-->>F: Lista alunos com percentual e proxima aula
```

## 9. Regras de negocio consolidadas

| Regra | Status |
| --- | --- |
| Login obrigatorio para operacoes de negocio | Implementado |
| Roles `admin` e `aluno` | Implementado |
| Cadastro do aluno por CPF | Implementado |
| CPF unico | Implementado |
| Nome, e-mail, WhatsApp, Telegram, cidade, estado e escolaridade | Implementado |
| Capacidade maxima de 200 alunos por turma | Implementado |
| Grupos automaticos de ate 5 alunos | Implementado |
| Matricula por CPF | Implementado |
| Janela de matricula entre 5 e 1 semanas antes do inicio | Implementado |
| Final delivery em 180 dias | Implementado |
| Acesso por 360 dias | Implementado |
| Curso com ate 40 aulas | Implementado |
| Video 30 min, texto 30 min, atividade 60 min | Implementado |
| Uma aula liberada por semana | Implementado |
| Ordem sequencial obrigatoria | Implementado |
| Cards de texto, imagem, video, PDF, link e embed | Implementado |
| Pagamento por aula paga no momento da conclusao | Implementado |
| Armazenar apenas metadados do cartao | Implementado |
| Progresso individual por aluno na turma | Implementado |
| Prova/atividade ENADE com 30 questoes objetivas | Implementado |
| Debito financeiro no final da semana | Implementado |
| Normalizacao de cidade/estado em tabelas proprias | Implementado |

## 10. Frontend

Rotas principais:

| Rota | Publico | Descricao |
| --- | --- | --- |
| `/login` | Todos | Login e registro |
| `/dashboard` | Autenticado | Perfil, matriculas e resumo |
| `/courses` | Autenticado | Catalogo e matricula |
| `/lessons` | Autenticado | Aulas liberadas, cards, conclusao e pagamento |
| `/admin` | Admin | Studio Admin para cursos e aulas |
| `/progress` | Autenticado | Progresso do aluno ou progresso da turma para admin |

Comportamentos relevantes:

- O frontend usa `VITE_API_URL`, com default `http://localhost:8080`.
- O token JWT e armazenado em `localStorage` como `ead-token`.
- O perfil exige CPF antes da matricula.
- O Studio Admin concentra cadastro de cursos e aulas.
- Em aulas pagas, o modal de cartao abre somente no momento da conclusao.

## 11. Variaveis de ambiente

| Variavel | Uso | Default |
| --- | --- | --- |
| `JWT_SECRET` | Assinatura JWT compartilhada | `super-secret-jwt-key` |
| `JWT_ALGORITHM` | Algoritmo JWT | `HS256` |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | Duracao do token | `720` |
| `ADMIN_REGISTRATION_CODE` | Codigo de criacao admin | `ead-admin-2026` |
| `VITE_API_URL` | URL base do frontend | `http://localhost:8080` |
| `COURSE_SERVICE_URL` | Consulta de curso pelo `lesson-service` | `http://localhost:8003` |
| `DATABASE_URL` | Banco por servico | definido no compose |

## 12. Como executar

```bash
docker compose up -d --build
```

Acessos:

- Frontend: `http://localhost:3000`
- Gateway health: `http://localhost:8080/health`
- Swagger Auth: `http://localhost:8001/docs`
- Swagger Users: `http://localhost:8002/docs`
- Swagger Courses: `http://localhost:8003/docs`
- Swagger Enrollments: `http://localhost:8004/docs`
- Swagger Lessons: `http://localhost:8005/docs`
- Swagger Progress: `http://localhost:8006/docs`
- Swagger Payments: `http://localhost:8007/docs`

## 13. Dados de demonstracao

O script `scripts/seed_examples.py` autentica uma conta administrativa, cria os
cursos abaixo quando ausentes e adiciona duas aulas a cada curso sem duplicar
ordens existentes:

1. **Fundamentos de Engenharia de Software**, turma 2027.1, duas aulas pagas.
2. **Introducao a Dados e Inteligencia Artificial**, turma 2027.1, duas aulas gratuitas.

```bash
EAD_ADMIN_EMAIL=admin@exemplo.com \
EAD_ADMIN_PASSWORD='troque-esta-senha' \
EAD_ADMIN_CODE='codigo-admin-do-ambiente' \
python scripts/seed_examples.py
```

## 14. CI/CD e validacao

O workflow `CI` executa, em pull requests e na branch `main`, os testes Python, o
build Vite e o build das nove imagens Docker. Apos sucesso na `main`, o workflow
`CD` publica as imagens no GHCR com tags `latest` e SHA completo.

Validacao executada em 03/12/2026:

- Pytest: 8/8 testes aprovados.
- Frontend: build Vite aprovado.
- Compose: `docker compose config --quiet` aprovado.
- CI: build de nove imagens aprovado.
- Studio Admin: dois cursos e quatro aulas criados e consultados.
- Seed: segunda execucao concluida sem duplicidades.
- Autorizacao: aluno bloqueado com HTTP 403 ao criar curso ou aula.
- Integridade: aula para curso inexistente bloqueada com HTTP 404.
- CD: 9/9 imagens publicadas no GHCR.

## 15. Limites de implantacao e revisao

As entregas do marco M5 estao descritas na secao 16. Para uso em producao, configurar segredos proprios, HTTPS, backups, tokenizacao segura de cartoes, credenciais de provedores e homologacao financeira. O modo `mock` simula autorizacoes e liquidacoes; nao realiza cobrancas reais. A liquidacao semanal depende do endpoint administrativo; nao ha agendador autonomo nesta versao.

A revisao de 03/12/2026 reforca as regras de identidade, autorizacao, localidades, datas, matriculas e valores. Tambem corrige o deslocamento de datas causado pelo fuso e a criacao de aulas orfas. A migracao de identidade exige backup e correcao manual de eventuais conflitos legados antes de continuar. A lista inicial de cidades nao e um cadastro oficial completo de municipios.

## 16. Entregas de Finalizacao (Fases 8 e 9 - Marco M5)

- **Normalizacao de Cidades e Estados (`user-service`):** tabelas `states` (27 UFs brasileiras) e `cities`, chaves estrangeiras `state_id` e `city_id` em `students`, endpoints `GET /users/locations/states`, `GET /users/locations/cities` e `POST /users/locations/cities`.
- **Prova Avaliativa ENADE (`lesson-service` + `progress-service`):** tabelas `enade_exams`, `enade_questions` (30 questoes objetivas obrigatorias A-E) e `enade_attempts`; endpoints `/lessons/{lesson_id}/exam`, `/lessons/{lesson_id}/exam/template`, `/lessons/{lesson_id}/exam/attempts` e `/lessons/{lesson_id}/exam/status/{user_id}`. Conclusao de aula com exame exige aprovacao previa no `progress-service`.
- **Debito Financeiro Semanal e Provedor Configuravel (`payment-service`):** validacao Luhn do cartao, tabela `weekly_settlement_batches`, modo `weekly_debit` (status `scheduled` com `scheduled_debit_at` no fechamento da semana), liquidacao em lote via `POST /payments/settlements/weekly/run` e adapter configuravel (`PAYMENT_PROVIDER=mock|stripe|mercadopago`).
- **Migracoes Versionadas (Alembic):** configuracao `alembic.ini`, `alembic/env.py` e revisoes `0001_*` nos 7 microsservicos, executadas automaticamente no entrypoint dos Dockerfiles.
- **Testes Automatizados:** suite `tests/test_business_rules.py` cobrindo localizacao normalizada, janela/grupos/prazos de matricula, prova ENADE de 30 questoes, validacao Luhn/debito semanal e integracao de progresso.
- **CI/CD:** workflows `CI` e `CD` para validar o projeto e publicar nove imagens Docker no GHCR.
- **Dados demonstrativos:** seed administrativo idempotente com dois cursos e quatro aulas.
- **Correções de integridade:** datas sem deslocamento de dia no frontend e bloqueio de aulas vinculadas a cursos inexistentes ou removidos.
