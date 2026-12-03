# Revisao final — 03/12/2026

O projeto original já implementava as seis regras de negócio apontadas na revisão da apresentação. As alterações reforçam os casos de borda, preservando o frontend React, gateway, sete microserviços e bancos PostgreSQL.

| Regra | Alteração |
| --- | --- |
| CPF e e-mail únicos | CPF com ou sem máscara converte para 11 dígitos; e-mail validado e normalizado; migration 0002 para dados existentes. Validação de formato do CPF, não de dígitos verificadores nem de titularidade oficial. |
| Perfil próprio | Autorização existente mantida e campos obrigatórios não aceitam nulo na atualização; testes de acesso entre usuários. |
| Matrícula única | CPF normalizado; bloqueio transacional por curso no PostgreSQL; conflito de unicidade retorna HTTP 409. |
| Datas de curso | Validação existente preservada e rejeição de valores nulos em campos obrigatórios na atualização. |
| Datas na interface | Datas sem horário agora são formatadas sem conversão UTC, evitando exibir o dia anterior no fuso do Brasil. |
| Valores | Valores monetários limitados a duas casas decimais; pagamento pelo valor exato da aula; bloqueio transacional por aluno/aula; curso pago exige preço positivo. |
| Localização | Comparação sem diferença de caixa, acentos e espaços repetidos; novas cidades serializadas por UF no PostgreSQL. A lista inicial de cidades não é exaustiva. |
| Integridade das aulas | O `lesson-service` consulta o curso antes da criação e bloqueia aulas vinculadas a curso inexistente ou removido. |
| Automação | CI executa testes, build do frontend e nove imagens; CD publica os artefatos no GHCR após CI aprovado na `main`. |

## Execução

Na raiz do repositório, com Docker Desktop ou Docker Engine + Compose:

```bash
docker compose up --build
```

Frontend: http://localhost:3000. Utilize o modo `mock` para demonstrar pagamentos com dados fictícios. Não forneça cartão real.

Em ambiente Python 3.12, para os testes de API:

```bash
python -m pip install -r requirements-dev.txt
python -m pytest -v
```

## Cursos de exemplo

O Studio Admin foi usado para criar os seguintes dados de demonstração:

- **Fundamentos de Engenharia de Software** — turma 2027.1, duas aulas pagas.
- **Introducao a Dados e Inteligencia Artificial** — turma 2027.1, duas aulas gratuitas.

O script `scripts/seed_examples.py` reproduz os mesmos registros de forma
idempotente e exige credenciais administrativas no ambiente. A segunda execução
foi validada sem duplicação de cursos ou ordens de aula.

## Verificação desta revisão

- Suite pytest: **8 testes aprovados**.
- Build do frontend com Vite: aprovado.
- `docker compose config --quiet`: aprovado.
- Build das nove imagens no GitHub Actions: aprovado.
- Fluxo administrativo no navegador: dois cursos e quatro aulas criados e listados.
- Autorização: criação de curso e aula por usuário `aluno` bloqueada com HTTP 403.
- Integridade: aula para curso inexistente bloqueada com HTTP 404.
- Seed executado duas vezes sem duplicação.
- CI e CD na branch `main`: aprovados, com 9/9 publicações de imagem no GHCR.

## Cuidados

A migration 0002 exige backup prévio da base. Se houver CPF inválido ou perfis duplicados após normalização, interrompe sem mesclar perfis; corrija os cadastros antes de repetir. Matrículas históricas preservam seu CPF registrado à época. As localidades legadas não são mescladas automaticamente. Os bloqueios concorrentes se destinam ao PostgreSQL; a suite de API usa SQLite e dependências simuladas.

Esta revisão não representa homologação de produção. O modo mock simula pagamentos, e o fechamento semanal depende da operação administrativa existente. A integração financeira real, segurança de produção, carga, observabilidade, homologação financeira e rotina de backups permanecem fora da validação realizada.
