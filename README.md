# SistemaCursos

<img src="assets/SistemaCursos.png" alt="Ícone do SistemaCursos" width="88" align="right">

O SistemaCursos é um aplicativo local de gestão para instituições de ensino.
Reúne cadastros, matrículas, mensalidades, pagamentos, frequência, relatórios e
backup em um único programa para Windows.

Foi pensado para uma instituição que precisa manter a rotina administrativa,
financeira e acadêmica em um único computador. O sistema utiliza um servidor HTTP
local, acessado pelo navegador em `http://127.0.0.1:8000`, mas não depende de
servidor externo, hospedagem, serviços em nuvem ou conexão com internet durante o
uso. O acesso é feito com um usuário por vez e sem tela de login.

## Interface

As imagens abaixo são capturas reais da aplicação, obtidas com dados fictícios
de demonstração.

<img src="docs/images/dashboard.png" alt="Painel do SistemaCursos com dados fictícios de demonstração" width="880">

Outras telas: [Alunos](docs/images/alunos.png) ·
[Financeiro](docs/images/financeiro.png) ·
[Relatórios](docs/images/relatorios.png).

## Funcionalidades

- **Cadastros:** responsáveis, alunos, professores, cursos e turmas, com busca,
  filtros, vínculos entre aluno e responsáveis e inativação lógica.
- **Cursos e turmas:** carga horária, duração, valor padrão, professor, dias da
  semana, horários, período e capacidade de vagas.
- **Matrículas:** matrícula por aluno, curso e turma, valor contratado,
  desconto fixo ou percentual, dia de vencimento, controle de vagas,
  transferência de turma, situações e histórico de alterações.
- **Financeiro:** geração mensal de cobranças por competência, pagamentos totais
  ou parciais, estornos auditados, saldos, situações de cobrança e recibos em
  PDF.
- **Frequência:** aulas por turma, lançamento individual e em lote, presenças,
  faltas, faltas justificadas e histórico de correções.
- **Relatórios:** 13 relatórios administrativos, financeiros e acadêmicos em PDF
  e Excel.
- **Painel:** indicadores de alunos, turmas, matrículas, valores recebidos e
  cobranças em aberto.
- **Backup e restauração:** backup automático diário às 23h no fuso
  `America/Sao_Paulo`, backup manual, verificação SHA-256 e de integridade do
  SQLite, restauração com backup de segurança e rollback.

## Tecnologias

| Camada | Uso no projeto |
|---|---|
| Interface | Jinja2, HTML, CSS e JavaScript próprios, sem CDN ou framework de UI |
| Web | FastAPI e Uvicorn em um único worker, restrito a `127.0.0.1` |
| Dados | SQLite em modo WAL, SQLAlchemy 2.x e Alembic (revisão `0005_attendance`) |
| Documentos | ReportLab para PDF e openpyxl para Excel |
| Distribuição | PyInstaller `onedir` e NSIS 3.13 com compactação Zlib |
| Qualidade | pytest e Ruff |

A aplicação requer Python 3.12 ou superior em desenvolvimento. O executável
Windows é gerado com Python 3.12 x64.

## Arquitetura

O sistema é uma aplicação web monolítica modular executada em um único processo:

```text
Navegador local
      │ HTTP em 127.0.0.1:8000
      ▼
FastAPI + Jinja2 + middlewares
      │
routers → services → SQLAlchemy → SQLite (WAL)
      │
ReportLab (PDF) · openpyxl (Excel)
```

- O servidor aceita conexões apenas em `127.0.0.1:8000`.
- A sessão local é usada somente para CSRF e mensagens flash; não há login,
  perfis ou token de configuração.
- As migrações Alembic são aplicadas automaticamente na inicialização.
- Em desenvolvimento, os dados ficam em `data/`; no programa instalado, ficam em
  `%PROGRAMDATA%\SistemaCursos`.
- O launcher Windows inicia o servidor, aguarda `/healthz`, abre o navegador
  quando o sistema está pronto, evita segunda instância e encerra com Ctrl+C.

Detalhes em [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md).

## Execução e instalação

### Programa instalado no Windows

O instalador e o pacote de entrega são gerados fora do repositório. Para
instalar:

1. Execute `SistemaCursos-Setup-0.1.0.exe` como administrador.
2. Mantenha a pasta padrão `C:\Program Files\SistemaCursos`.
3. Conclua a instalação e abra **Abrir SistemaCursos** no menu Iniciar.
4. O navegador padrão abre o painel em `http://127.0.0.1:8000`.

O programa instalado não precisa de Python, Git, Node.js, WSL ou ambiente
virtual. Consulte [`docs/INSTALACAO-USUARIO.md`](docs/INSTALACAO-USUARIO.md) e
[`docs/MANUAL-OPERACAO.md`](docs/MANUAL-OPERACAO.md).

### Ambiente de desenvolvimento

```bash
python3 -m venv .venv
.venv/bin/python -m pip install --upgrade pip
.venv/bin/python -m pip install -r requirements-dev.txt
.venv/bin/python run.py
```

No Windows, os scripts auxiliares equivalentes são:

```bat
scripts\setup_dev.bat
scripts\start.bat
```

Abra `http://127.0.0.1:8000`. Para recarga automática em desenvolvimento:

```bash
SC_RELOAD=1 .venv/bin/python run.py
```

As variáveis de ambiente e a organização do código estão em
[`docs/DEVELOPMENT.md`](docs/DEVELOPMENT.md).

### Executável e instalador Windows

Em um Windows x64 com Python 3.12 x64 e NSIS 3.13:

```powershell
.\build\windows\build.ps1
```

O script gera o executável em `dist\SistemaCursos\` e o instalador em
`dist\installer\SistemaCursos-Setup-0.1.0.exe`. Para gerar somente o executável,
use `-SkipInstaller`. Os artefatos são ignorados pelo Git e não fazem parte do
repositório. Consulte [`docs/BUILD-WINDOWS.md`](docs/BUILD-WINDOWS.md).

## Dados e backup

No programa instalado no Windows:

| Item | Local |
|---|---|
| Programa | `C:\Program Files\SistemaCursos` |
| Dados, banco e backups | `C:\ProgramData\SistemaCursos` |
| Banco de dados | `C:\ProgramData\SistemaCursos\sistema.db` |
| Backups automáticos | `C:\ProgramData\SistemaCursos\backups\automaticos` |
| Backups manuais e de segurança | `C:\ProgramData\SistemaCursos\backups\manuais` |

O banco nunca fica em `Program Files`. Atualizações, reinstalações e a
desinstalação normal preservam os dados em `ProgramData`. A remoção permanente
é uma ação separada, exige confirmação digitada (`APAGAR`) e é irreversível.

Consulte [`docs/GUIA-BACKUP-RESTAURACAO.md`](docs/GUIA-BACKUP-RESTAURACAO.md)
para o procedimento do usuário e [`docs/BACKUP.md`](docs/BACKUP.md) para os
detalhes técnicos.

## Testes e qualidade

A suíte automatizada usa `pytest`, banco SQLite isolado por teste e dados
fictícios. A última execução registrada aprovou **283 testes**; esse número é o
resultado histórico da última validação da versão 0.1.0.

```bash
.venv/bin/python -m pytest
.venv/bin/ruff check app tests scripts run.py launcher.py build/windows/build_checks.py
```

Migrações em um diretório descartável:

```bash
rm -rf /tmp/sistemacursos-alembic
mkdir -p /tmp/sistemacursos-alembic
SC_DATA_DIR=/tmp/sistemacursos-alembic .venv/bin/python -m alembic upgrade head
SC_DATA_DIR=/tmp/sistemacursos-alembic .venv/bin/python -m alembic check
```

O repositório não inclui workflow de CI; as verificações são executadas
localmente. Consulte [`docs/TESTING.md`](docs/TESTING.md) para escopo e
limitações da validação.

## Segurança e operação local

- O servidor escuta somente em `127.0.0.1:8000`; não há acesso por LAN, internet
  ou outro computador.
- Não há autenticação por decisão de arquitetura para uso individual local.
- Todos os formulários POST usam CSRF; o cookie de sessão é assinado, `HttpOnly`
  e `SameSite=Lax`.
- As respostas incluem CSP, `X-Frame-Options`, `X-Content-Type-Options`,
  `Referrer-Policy` e `Permissions-Policy`.
- Consultas usam SQLAlchemy; o banco usa chaves estrangeiras e exclusão lógica.
- O arquivo `secret.key` protege apenas a sessão local/CSRF e não é versionado.
- O instalador não cria regras de firewall nem configurações de rede.

Detalhes e recomendações em [`docs/SECURITY.md`](docs/SECURITY.md).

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

## Documentação

- **Uso:** [`Instalação`](docs/INSTALACAO-USUARIO.md), [`Manual de operação`](docs/MANUAL-OPERACAO.md),
  [`Backup e restauração`](docs/GUIA-BACKUP-RESTAURACAO.md) e
  [`Recuperação`](docs/RECUPERACAO.md).
- **Desenvolvimento:** [`Arquitetura`](docs/ARCHITECTURE.md),
  [`Desenvolvimento`](docs/DEVELOPMENT.md), [`Banco de dados`](docs/DATABASE.md),
  [`Testes`](docs/TESTING.md) e [`Segurança`](docs/SECURITY.md).
- **Build e implantação:** [`Build Windows`](docs/BUILD-WINDOWS.md),
  [`Implantação Windows`](docs/INSTALACAO-WINDOWS.md),
  [`Checklist de implantação`](docs/CHECKLIST-IMPLANTACAO.md) e
  [`Homologação em segundo computador`](docs/HOMOLOGACAO-COMPUTADOR-B.md).
- **Referência técnica de backup:** [`docs/BACKUP.md`](docs/BACKUP.md).
- **Contribuição:** [`CONTRIBUTING.md`](CONTRIBUTING.md).

## Estado do projeto

A versão **0.1.0** foi concluída e instalada com sucesso em ambiente Windows de
destino. Este repositório mantém o código-fonte, os testes, os scripts de build e
a documentação; executáveis, instaladores, pacotes de entrega, bancos, backups e
segredos não são versionados.

## Licença e direitos autorais

Este repositório **não possui arquivo `LICENSE` e não concede uma licença de
código aberto** (MIT, GPL, Apache ou equivalente). A publicação do código não
autoriza reutilização, modificação ou redistribuição além do permitido pela
legislação aplicável e pelos direitos autorais dos respectivos titulares.

Avisos de direitos autorais e licenças de dependências de terceiros devem ser
preservados. Consulte [`CONTRIBUTING.md`](CONTRIBUTING.md) antes de propor
contribuições.
