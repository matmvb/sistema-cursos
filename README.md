# SistemaCursos — Sistema de Gestão de Cursos

Aplicação web local para gestão administrativa, financeira e acadêmica de uma
instituição de ensino. Foi projetada para uso individual em um único computador
Windows, com acesso pelo navegador em `http://127.0.0.1:8000`.

O sistema funciona **offline**, sem login, sem perfis de usuário e sem acesso pela
rede local. O banco de dados fica no próprio computador, separado dos binários do
programa.

## Objetivo

Oferecer uma solução completa e de baixa manutenção para uma instituição de ensino
controlar cadastros, matrículas, mensalidades, pagamentos, recibos, frequência,
relatórios e backups em um único computador, sem depender de internet, nuvem ou
servidor externo.

## Funcionalidades

- Cadastro de responsáveis, alunos, professores, cursos e turmas.
- Matrículas, transferências, situações e controle de vagas.
- Mensalidades, pagamentos totais/parciais, estornos, saldos e recibos em PDF.
- Frequência por aula, presenças, faltas, faltas justificadas e histórico.
- Relatórios administrativos, financeiros e acadêmicos em PDF e Excel.
- Dashboard com indicadores calculados a partir dos dados cadastrados.
- Backup automático diário, backup manual, verificação de integridade SHA-256,
  restauração controlada com backup de segurança e rollback.

## Tecnologias

- **Python 3.12+**
- **FastAPI** e **Uvicorn** (um único worker, bind em `127.0.0.1`)
- **SQLite** em modo WAL, **SQLAlchemy 2.x** e **Alembic**
- **Jinja2**, HTML, CSS e JavaScript sem frameworks de UI ou CDN
- **ReportLab** para recibos e relatórios em PDF
- **openpyxl** para exportação em Excel
- **PyInstaller** para o executável Windows (`onedir`)
- **NSIS 3.13** com compactação Zlib para o instalador Windows

## Arquitetura geral

Aplicação **monolítica modular** executada em um único processo local:

```text
Navegador local  ──HTTP (127.0.0.1)──▶  Uvicorn (1 worker)
                                            │
                             FastAPI + Jinja2 + middlewares
                                            │
                       routers → services → SQLAlchemy → SQLite (WAL)
                                            │
                       PDF (ReportLab) · Excel (openpyxl)
```

- O servidor escuta exclusivamente em `127.0.0.1:8000`; não há bind externo,
  firewall ou descoberta de rede.
- A sessão local é usada apenas para CSRF e mensagens flash. Não há tela de
  login, senha, token de configuração ou perfil de acesso.
- Operações financeiras e históricos usam valores em centavos, exclusão lógica
  quando aplicável e trilha de auditoria.
- As migrações Alembic são aplicadas automaticamente na inicialização.
- O executável Windows inicia o servidor, confirma `/healthz`, abre o navegador
  padrão uma única vez quando o servidor está pronto, detecta porta ocupada,
  evita segunda instância e encerra com Ctrl+C.

Detalhes em [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md).

## Requisitos

### Para usar o programa instalado

- Windows x64. A referência validada é Windows 11 x64; o Windows 10 não foi
  validado separadamente.
- Navegador atualizado (Microsoft Edge, Google Chrome ou Mozilla Firefox).
- Permissão de administrador apenas para instalar ou desinstalar.
- Espaço em disco para o programa e para os dados.
- Internet não é necessária para instalar nem para usar o sistema.

### Para desenvolvimento

- Python 3.12 ou superior (o build Windows usa Python 3.12 x64).
- Ambiente virtual Python e as dependências de `requirements-dev.txt`.
- Para gerar os artefatos Windows: ferramentas de `requirements-build.txt` e
  NSIS 3.13, em Windows x64.

## Estrutura do repositório

```text
app/
  core/          configuração, CSRF/sessão local, logs, formatação e manutenção
  database/      engine SQLite, sessões e migrações Alembic
  models/        modelos SQLAlchemy
  schemas/       validação e normalização Pydantic
  routers/       rotas HTTP da aplicação
  services/      regras de negócio, relatórios e backup
  templates/     templates Jinja2
  static/        CSS, JavaScript e imagens locais
assets/          ícone e imagem do projeto
build/windows/   scripts e checagens de build Windows
docs/            documentação técnica e de uso
installer/       script NSIS e scripts auxiliares do instalador
scripts/         inicialização, diagnóstico e preparação de ambiente
tests/           suíte automatizada pytest
launcher.py      launcher do executável Windows
run.py           entrada de desenvolvimento
SistemaCursos.spec  especificação PyInstaller
```

Diretórios e arquivos gerados localmente — como `.venv/`, `dist/`, `data/`,
`backups/`, `build/SistemaCursos/`, logs, caches, bancos e segredos — não são
versionados. Consulte [`.gitignore`](.gitignore).

## Instalação e execução para desenvolvimento

### Windows

```bat
scripts\setup_dev.bat
scripts\start.bat
```

### Linux/macOS

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements-dev.txt
scripts/start.sh
```

Também é possível iniciar diretamente:

```bash
.venv/bin/python run.py
```

Abra `http://127.0.0.1:8000`. O sistema abre diretamente no painel, sem login.
Para desenvolvimento com recarga automática:

```bash
SC_RELOAD=1 .venv/bin/python run.py
```

Em desenvolvimento, os dados ficam em `data/` na raiz do projeto, salvo quando
`SC_DATA_DIR` apontar para outro diretório. Variáveis de ambiente relevantes
estão descritas em [`docs/DEVELOPMENT.md`](docs/DEVELOPMENT.md).

## Testes

A suíte automatizada utiliza `pytest` com banco temporário isolado por teste e
dados fictícios:

```bash
.venv/bin/python -m pytest
```

Verificações de qualidade e banco:

```bash
.venv/bin/ruff check app tests scripts run.py launcher.py build/windows/build_checks.py
SC_DATA_DIR=/tmp/sistemacursos-alembic .venv/bin/python -m alembic upgrade head
SC_DATA_DIR=/tmp/sistemacursos-alembic .venv/bin/python -m alembic check
```

Estado documentado: **283 testes aprovados**, Ruff sem apontamentos e Alembic
sem novas operações. Consulte [`docs/TESTING.md`](docs/TESTING.md) para escopo,
limitações e validação manual em Windows.

## Build Windows e instalador NSIS

O executável e o instalador são gerados apenas no ambiente de build Windows e
**não são versionados neste repositório**:

```powershell
.\build\windows\build.ps1
```

Para gerar somente o executável:

```powershell
.\build\windows\build.ps1 -SkipInstaller
```

O modo completo gera:

```text
dist\SistemaCursos\SistemaCursos.exe
dist\installer\SistemaCursos-Setup-0.1.0.exe
```

O instalador usa NSIS 3.13, compactação Zlib, sem LZMA e sem plugins de
terceiros. Instala o programa em `C:\Program Files\SistemaCursos` por padrão e
mantém os dados em `%PROGRAMDATA%\SistemaCursos`. Consulte
[`docs/BUILD-WINDOWS.md`](docs/BUILD-WINDOWS.md) e
[`build/windows/README.md`](build/windows/README.md).

## Dados, backup e restauração

No programa instalado:

- Programa: `C:\Program Files\SistemaCursos`.
- Dados persistentes: `C:\ProgramData\SistemaCursos`.
- Banco de dados: `C:\ProgramData\SistemaCursos\sistema.db`.
- Backups automáticos: `C:\ProgramData\SistemaCursos\backups\automaticos`.
- Backups manuais e de segurança: `C:\ProgramData\SistemaCursos\backups\manuais`.

O banco nunca fica em `Program Files`. Atualizações, reinstalações e a
desinstalação normal preservam os dados em `ProgramData`. A remoção permanente
dos dados é uma operação separada e exige confirmação digitada (`APAGAR`).

O sistema gera backup automático diário às 23:00 `America/Sao_Paulo` e permite
backup manual, verificação SHA-256/integridade SQLite e restauração com backup
de segurança e rollback. Consulte [`docs/GUIA-BACKUP-RESTAURACAO.md`](docs/GUIA-BACKUP-RESTAURACAO.md)
e [`docs/BACKUP.md`](docs/BACKUP.md).

## Segurança e operação local

- Escuta exclusivamente em `127.0.0.1:8000`; não há acesso por LAN, internet ou
  outro computador.
- Sem autenticação por design; o uso é individual no computador local.
- CSRF em todos os formulários POST.
- Cookies de sessão assinados, `HttpOnly` e `SameSite=Lax`.
- Cabeçalhos CSP, `X-Frame-Options`, `X-Content-Type-Options`,
  `Referrer-Policy` e `Permissions-Policy`.
- Consultas parametrizadas via SQLAlchemy; integridade referencial no SQLite.
- O arquivo `secret.key` protege apenas a sessão local/CSRF e não é versionado.
- O instalador não cria regras de firewall nem configurações de rede.
- Nenhum dado real de alunos, responsáveis ou pagamentos deve ser usado em
  testes, exemplos ou issues.

Consulte [`docs/SECURITY.md`](docs/SECURITY.md).

## Limitações conhecidas

- Windows 10 não foi validado separadamente; a referência validada é Windows 11
  x64.
- Executável e instalador não possuem assinatura digital; o Windows pode exibir
  avisos do SmartScreen ou do antivírus.
- Não há serviço Windows nem inicialização automática com o sistema operacional.
- O encerramento recomendado é **Ctrl+C** na janela de controle; o fechamento
  pelo “X” do console não foi validado.
- A restauração substitui o banco inteiro; não há restauração parcial por
  tabela.
- Os backups ficam no computador local; não há envio automático para nuvem,
  e-mail ou mídia externa.
- O sistema não é multiusuário e não possui autenticação.
- Não há integração com impressora; recibos e relatórios são gerados em PDF e
  Excel.

## Estado atual

- Versão **0.1.0** concluída e instalada com sucesso em ambiente Windows de
  destino.
- Suíte automatizada documentada com **283 testes aprovados**.
- O código-fonte, scripts de build, documentação e testes estão neste
  repositório; executáveis, instaladores, pacotes de entrega, dados locais e
  segredos não são versionados.
- Este repositório está preparado para publicação como projeto de portfólio; a
  documentação para o usuário final também está disponível em
  [`docs/MANUAL-OPERACAO.md`](docs/MANUAL-OPERACAO.md) e
  [`docs/INSTALACAO-USUARIO.md`](docs/INSTALACAO-USUARIO.md).

## Documentação

- [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) — arquitetura e decisões técnicas.
- [`docs/DEVELOPMENT.md`](docs/DEVELOPMENT.md) — ambiente e fluxo de desenvolvimento.
- [`docs/BUILD-WINDOWS.md`](docs/BUILD-WINDOWS.md) — executável e instalador Windows.
- [`docs/TESTING.md`](docs/TESTING.md) — testes, lint e verificações.
- [`docs/SECURITY.md`](docs/SECURITY.md) — modelo de segurança e privacidade.
- [`docs/DATABASE.md`](docs/DATABASE.md) — banco de dados e migrações.
- [`docs/BACKUP.md`](docs/BACKUP.md) — referência técnica de backup e restauração.
- [`docs/INSTALACAO-USUARIO.md`](docs/INSTALACAO-USUARIO.md) — instalação para o usuário.
- [`docs/MANUAL-OPERACAO.md`](docs/MANUAL-OPERACAO.md) — manual de operação.
- [`docs/GUIA-BACKUP-RESTAURACAO.md`](docs/GUIA-BACKUP-RESTAURACAO.md) — backup e restauração para o usuário.
- [`docs/RECUPERACAO.md`](docs/RECUPERACAO.md) — recuperação e diagnóstico.
- [`docs/INSTALACAO-WINDOWS.md`](docs/INSTALACAO-WINDOWS.md) — referência técnica de implantação Windows.
- [`docs/CHECKLIST-IMPLANTACAO.md`](docs/CHECKLIST-IMPLANTACAO.md) — checklist de implantação.
- [`docs/HOMOLOGACAO-COMPUTADOR-B.md`](docs/HOMOLOGACAO-COMPUTADOR-B.md) — roteiro de homologação em segundo computador.
- [`CONTRIBUTING.md`](CONTRIBUTING.md) — diretrizes para contribuições.

## Licença e direitos autorais

Este repositório **não possui arquivo `LICENSE` e não concede uma licença de
código aberto** (MIT, GPL, Apache ou equivalente). A publicação do código não
autoriza reutilização, modificação ou redistribuição além do permitido pela
legislação aplicável e pelos direitos autorais dos respectivos titulares.

Os avisos de direitos autorais e licenças de dependências de terceiros devem ser
preservados. Consulte [`CONTRIBUTING.md`](CONTRIBUTING.md) antes de propor
contribuições.
