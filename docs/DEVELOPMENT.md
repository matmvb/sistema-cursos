# Desenvolvimento

Este documento é destinado a quem vai estudar, manter ou evoluir o código do
SistemaCursos. Para instalar o programa pronto, use a documentação de usuário em
[`INSTALACAO-USUARIO.md`](INSTALACAO-USUARIO.md) e
[`MANUAL-OPERACAO.md`](MANUAL-OPERACAO.md). Para gerar binários Windows, consulte
[`BUILD-WINDOWS.md`](BUILD-WINDOWS.md). Para recuperação e manutenção de dados,
consulte [`RECUPERACAO.md`](RECUPERACAO.md) e [`BACKUP.md`](BACKUP.md).

## 1. Pré-requisitos

- Python **3.12 ou superior** (o build Windows valida Python 3.12 x64).
- Git, caso vá versionar ou contribuir com o código.
- Nenhuma ferramenta de banco externa: o projeto usa SQLite embutido.
- Para gerar artefatos Windows: PyInstaller e NSIS 3.13 no Windows x64.

As dependências de execução, desenvolvimento e build estão fixadas em:

- `requirements.txt` — dependências de produção.
- `requirements-dev.txt` — inclui produção + testes e lint.
- `requirements-build.txt` — inclui produção + PyInstaller.

## 2. Preparar o ambiente

### Windows

```bat
scripts\setup_dev.bat
```

O script cria `.venv`, atualiza o pip e instala `requirements-dev.txt`.

### Linux/macOS

```bash
python3 -m venv .venv
.venv/bin/python -m pip install --upgrade pip
.venv/bin/python -m pip install -r requirements-dev.txt
```

## 3. Executar em desenvolvimento

```bash
.venv/bin/python run.py
```

No Windows, com o ambiente já preparado:

```bat
scripts\start.bat
```

Acesse `http://127.0.0.1:8000`. O painel abre diretamente, sem autenticação.

Recarga automática para desenvolvimento:

```bash
SC_RELOAD=1 .venv/bin/python run.py
```

O servidor sempre escuta em `127.0.0.1`. A configuração rejeita qualquer outro
valor para `SC_HOST`.

### Variáveis de ambiente

As configurações usam o prefixo `SC_` (lidas por `app/core/config.py`):

| Variável | Uso |
|---|---|
| `SC_DATA_DIR` | Pasta de dados (banco, logs, backups e segredo de sessão) |
| `SC_BACKUP_DIR` | Pasta de backups; padrão `<data>/backups` |
| `SC_HOST` | Fixo em `127.0.0.1`; outros valores são rejeitados |
| `SC_PORT` | Porta HTTP; padrão `8000` |
| `SC_LOG_LEVEL` | Nível de log; padrão `INFO` |
| `SC_RELOAD` | `1` ativa recarga automática no `run.py` (apenas desenvolvimento) |

Também existem opções `SC_BACKUP_*` para agendamento, retenção e limites de
espaço; os valores padrão estão em `app/core/config.py`.

Em desenvolvimento, a pasta padrão de dados é `./data/` na raiz do projeto,
ignorada pelo Git. No executável congelado, o padrão passa a ser
`%PROGRAMDATA%\SistemaCursos` no Windows.

## 4. Organização do código

- `app/core/` — configuração, segurança/CSRF, logs, formatação, manutenção,
  paginação, finanças, matrículas, frequência e relatórios.
- `app/database/` — engine SQLite, sessão, PRAGMAs, saúde do banco e ambiente
  Alembic.
- `app/models/` — modelos SQLAlchemy.
- `app/schemas/` — validação e normalização de entrada com Pydantic.
- `app/routers/` — rotas HTTP FastAPI.
- `app/services/` — regras de negócio, relatórios, backup e agendamento.
- `app/templates/` — templates Jinja2.
- `app/static/` — CSS, JavaScript e imagens locais, sem CDN.
- `tests/` — suíte automatizada com `pytest`.
- `scripts/` — preparação de ambiente, inicialização e diagnóstico.
- `build/windows/` — build do executável e do instalador.
- `installer/` — script NSIS e scripts auxiliares do instalador.

## 5. Banco de dados e migrações

- Banco SQLite em `sistema.db` dentro da pasta de dados.
- Migrações em `app/database/migrations/versions/`.
- Revisão atual do schema: `0005_attendance`.
- As migrações são aplicadas automaticamente no startup da aplicação
  (`alembic upgrade head`).
- PRAGMAs por conexão: `foreign_keys=ON`, `journal_mode=WAL`,
  `synchronous=NORMAL`, `busy_timeout=10000`.

Para executar manualmente em um diretório isolado:

```bash
SC_DATA_DIR=/tmp/sistemacursos-dev .venv/bin/python -m alembic upgrade head
SC_DATA_DIR=/tmp/sistemacursos-dev .venv/bin/python -m alembic check
```

Não altere migrações já aplicadas: crie uma nova revisão para mudanças de
schema. Regras de negócio financeiras, de matrícula e de frequência devem ser
alteradas com cuidado e cobertas por testes.

Detalhes do modelo em [`DATABASE.md`](DATABASE.md).

## 6. Convenções do projeto

- Valores monetários são armazenados em centavos (`INTEGER`), sem `float`.
- Exclusão de pessoas e cadastros é lógica; registros financeiros não são
  apagados e correções usam estorno auditado.
- A aplicação é individual, offline e local: não reintroduza login, perfis,
  bind externo, descoberta de rede ou firewall.
- Não adicione CDN, fontes externas, telemetria ou chamadas a serviços de
  terceiros.
- Não inclua caminhos absolutos do ambiente de desenvolvimento no código.
- Não inclua dados reais, segredos, tokens, bancos, backups ou logs no
  repositório.
- Formatação e lint usam Ruff (configurado em `pyproject.toml`).

## 7. Testes e verificações

```bash
.venv/bin/python -m pytest
.venv/bin/ruff check app tests scripts run.py launcher.py build/windows/build_checks.py
```

Consulte [`TESTING.md`](TESTING.md) para o escopo dos testes e limites da
validação.

## 8. Fluxo de contribuição

Leia [`../CONTRIBUTING.md`](../CONTRIBUTING.md). Antes de abrir uma alteração:

1. Crie um branch a partir de `main`.
2. Mantenha a alteração focada e documentada.
3. Execute testes, Ruff e `alembic check`.
4. Verifique `git status` e `git diff` para não incluir dados ou artefatos
   ignorados.
5. Não altere licença ou direitos autorais sem autorização dos titulares.
