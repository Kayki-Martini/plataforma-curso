# Plataforma EAD em Microservicos (Versao Final)

Sistema completo para gestao de cursos online (EAD) com arquitetura de microservicos, API Gateway, bancos isolados por servico, migracoes versionadas com Alembic, frontend React + Vite + Tailwind, testes automatizados e orquestracao com Docker Compose.

## Servicos

- `auth-service`: login, registro, JWT e roles (`admin`, `aluno`)
- `user-service`: perfil dos alunos com CPF unico e normalizacao de `states` (27 UFs) e `cities` (RN-06)
- `course-service`: catalogo e turmas com capacidade maxima de 200 alunos
- `enrollment-service`: matriculas por CPF, grupos de ate 5 alunos, janela de 5 a 1 semanas antes do inicio e prazos de 180/360 dias
- `lesson-service`: aulas em cards, ordem obrigatoria, preco por aula, liberacao semanal e modulo de **Prova ENADE (30 questoes objetivas)** (RF-11 / RN-25)
- `progress-service`: conclusao sequencial das aulas, validacao de aprovacao ENADE, percentual de progresso e leitura da turma por aluno
- `payment-service`: pagamentos por aula via cartao de credito (validacao Luhn, sem persistir PAN/CVV), **debito semanal agendado + liquidacao em lote** (RF-12 / RN-37) e adapter configuravel (`mock`, `stripe`, `mercadopago`)
- `gateway`: roteamento central via Nginx
- `frontend`: dashboard web React (Aluno e Studio Admin com abas Cursos, Aulas e Financeiro/Debito Semanal)

## Documentacao tecnica

- [Documentacao tecnica em PDF](docs/SISTEMA_EAD_DOCUMENTACAO.pdf)
- [Fonte da documentacao em Markdown](docs/SISTEMA_EAD_DOCUMENTACAO.md)

Para regenerar o PDF:

```bash
python -m pip install -r docs/requirements.txt
python docs/generate_project_pdf.py
```

## Como rodar

1. Opcionalmente copie `.env.example` para `.env` e ajuste os valores (`PAYMENT_PROVIDER=mock|stripe|mercadopago`).
2. Suba toda a stack (cada servico aplica `alembic upgrade head` automaticamente na inicializacao):

```bash
docker compose up --build
```

3. Acesse:

- Frontend: `http://localhost:3000`
- Gateway: `http://localhost:8080/health`
- Swagger:
  - Auth: `http://localhost:8001/docs`
  - Users: `http://localhost:8002/docs`
  - Courses: `http://localhost:8003/docs`
  - Enrollments: `http://localhost:8004/docs`
  - Lessons: `http://localhost:8005/docs`
  - Progress: `http://localhost:8006/docs`
  - Payments: `http://localhost:8007/docs`

## Revisao final das regras de negocio (03/12/2026)

- CPF canonico (11 digitos) e e-mail normalizado/unico; perfil protegido por titularidade.
- Localidades comparadas sem diferencas de caixa, acentos e espacos repetidos.
- Matriculas serializadas por curso e pagamentos por aluno/aula no PostgreSQL para evitar duplicidades concorrentes.
- Validacao de datas, capacidade e valores monetarios; pagamento pelo valor exato da aula.
- Migracao `0002_identity`: faca backup antes de atualizar uma base existente. Caso existam CPFs invalidos ou duplicidades apos normalizacao, a migracao interrompe para revisao manual, sem mesclar perfis.
- `PAYMENT_PROVIDER=mock` e apenas demonstracao, sem cobranca real. Liquidacao semanal via endpoint administrativo. Nao use dados reais de cartao no ambiente de demonstracao.

Veja [REVISAO_FINAL.md](docs/REVISAO_FINAL.md) para as alteracoes, testes e limites de validacao.

## Cursos de exemplo

Com a stack em execucao, o seed abaixo cria idempotentemente os dois cursos de
demonstracao e suas quatro aulas usando uma conta administradora:

```bash
EAD_ADMIN_EMAIL=admin@exemplo.com \
EAD_ADMIN_PASSWORD='troque-esta-senha' \
EAD_ADMIN_CODE='codigo-admin-do-ambiente' \
python scripts/seed_examples.py
```

## Testes automatizados

```bash
python -m pip install -r requirements-dev.txt
pytest -v
```

## CI/CD

O GitHub Actions executa automaticamente o workflow **CI** em pull requests e
atualizacoes da branch `main`:

1. executa os testes de backend;
2. compila o frontend;
3. compila todas as imagens Docker da aplicacao.

Quando o CI termina com sucesso na `main`, o workflow **CD** publica as imagens
de frontend, gateway e microservicos no GitHub Container Registry:

```text
ghcr.io/kayki-martini/plataforma-curso/<servico>:latest
```

Cada imagem tambem recebe uma tag imutavel com o SHA completo do commit. Para
um endereco de API diferente durante o build do frontend, configure a variavel
de Actions `VITE_API_URL` no repositorio antes de executar o CD. Sem essa
variavel, o build usa `http://localhost:8080`, como no Docker Compose local.

O CD pode ser executado novamente manualmente em **Actions > CD > Run
workflow**, sempre a partir da branch `main`.

Para atualizar um servidor que usa Docker Compose, autentique-o no GHCR e
substitua as imagens locais pelas publicadas:

```bash
docker compose -f docker-compose.yml -f docker-compose.production.yml pull
docker compose -f docker-compose.yml -f docker-compose.production.yml up -d --no-build
```
