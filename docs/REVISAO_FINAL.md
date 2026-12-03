# Revisão final — 03/12/2026

O projeto original já implementava as seis regras de negócio apontadas na revisão da apresentação. As alterações reforçam os casos de borda, preservando o frontend React, gateway, sete microserviços e bancos PostgreSQL.

| Regra | Alteração |
| --- | --- |
| CPF e e-mail únicos | CPF com ou sem máscara converte para 11 dígitos; e-mail validado e normalizado; migration 0002 para dados existentes. Validação de formato do CPF, não de dígitos verificadores nem de titularidade oficial. |
| Perfil próprio | Autorização existente mantida e campos obrigatórios não aceitam nulo na atualização; testes de acesso entre usuários. |
| Matrícula única | CPF normalizado; bloqueio transacional por curso no PostgreSQL; conflito de unicidade retorna HTTP 409. |
| Datas de curso | Validação existente preservada e rejeição de valores nulos em campos obrigatórios na atualização. |
| Valores | Valores monetários limitados a duas casas decimais; pagamento pelo valor exato da aula; bloqueio transacional por aluno/aula; curso pago exige preço positivo. |
| Localização | Comparação sem diferença de caixa, acentos e espaços repetidos; novas cidades serializadas por UF no PostgreSQL. A lista inicial de cidades não é exaustiva. |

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

## Verificação desta revisão

- Compilação sintática de 31 arquivos Python: aprovada.
- Análise sintática de App.jsx e main.jsx: aprovada (parser TypeScript/JSX, não equivale a build Vite).
- Leitura do YAML do Compose: aprovada; 16 serviços declarados (não equivale a `docker compose config`).
- Seis verificações diretas de funções puras de normalização: aprovadas.
- Suite pytest: bloqueada na coleta por falta de `python-jose`; a instalação de dependências não foi possível neste ambiente. Os testes de regressão acrescentados não foram executados integralmente.
- Docker, execução integrada, migração no PostgreSQL, concorrência e build Vite: não verificados neste ambiente.

## Cuidados

A migration 0002 exige backup prévio da base. Se houver CPF inválido ou perfis duplicados após normalização, interrompe sem mesclar perfis; corrija os cadastros antes de repetir. Matrículas históricas preservam seu CPF registrado à época. As localidades legadas não são mescladas automaticamente. Os bloqueios concorrentes se destinam ao PostgreSQL; a suite de API usa SQLite e dependências simuladas.

Esta revisão não representa homologação de produção. O modo mock simula pagamentos, e o fechamento semanal depende da operação administrativa existente. A integração financeira real, segurança de produção, homologação e backups permanecem fora da validação realizada.
