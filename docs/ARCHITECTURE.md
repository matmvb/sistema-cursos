# Arquitetura

## Visão geral

Aplicação web **monolítica modular**, executada em um único processo no próprio
computador do usuário. O acesso é feito apenas pelo navegador, em
`http://127.0.0.1:8000`. Não há estações clientes, autenticação ou dependência de
internet.

```
Navegador local  ──HTTP (loopback)──▶  Uvicorn (1 worker, 127.0.0.1)
                                            │
                             FastAPI + Jinja2 + middlewares
                                            │
                       routers → services → SQLAlchemy → SQLite (WAL)
                                            │
                       PDF de recibo (ReportLab) · Excel (openpyxl)
```

## Decisões estruturantes

| Decisão | Motivo |
|---|---|
| Um único worker Uvicorn | SQLite tem um escritor por vez; evita locks e corrupção. |
| Bind exclusivo em `127.0.0.1` | Uso individual; nenhuma interface externa é exposta. |
| Endpoints síncronos (`def`) | Executam no threadpool do FastAPI, sem bloquear o event loop. |
| Sessão SQLAlchemy por requisição | Isolamento e fechamento garantido via dependência `get_db`. |
| SQLite em WAL + `busy_timeout` | Leitura concorrente com escrita curta; retry natural em locks. |
| Dinheiro em centavos (INTEGER) | Elimina erro de ponto flutuante nas etapas financeiras. |
| Datas ISO no banco, `DD/MM/AAAA` na tela | Consultas estáveis e formato brasileiro na interface. |
| Jinja2 + CSS/JS próprios, sem CDN | Funciona offline e reduz dependências. |
| Alembic desde a fundação | Evolução segura do schema em atualizações. |
| Configuração em `%PROGRAMDATA%` | Atualizações não apagam dados nem segredo de sessão. |

## Camadas

- **`app/core`** — configuração (`config.py`), CSRF/segredo de sessão
  (`security.py`), logs rotativos (`logging_config.py`), formatação
  (`formatting.py`) e verificação de manutenção.
- **`app/database`** — engine, PRAGMAs, fábrica de sessões, verificação de saúde e
  execução das migrações. `Base` define convenção de nomes de constraints
  (necessária ao modo *batch* do SQLite).
- **`app/models`** — tabelas SQLAlchemy: fundação, pessoas, cursos, turmas,
  matrículas/histórico, financeiro/recibos, frequência e configurações.
- **`app/schemas`** — normalização/validação Pydantic dos cadastros.
- **`app/services`** — regras e infraestrutura: auditoria, painel, backup,
  relatórios e CRUD dos cadastros.
- **`app/routers`** — HTTP: `dashboard`, `server_info`, `health`, `guardians`,
  `students`, `teachers`, `courses`, `classes`, `enrollments`, `finance`,
  `attendance`, `reports` e `backup`.
- **`app/templates` / `app/static`** — interface Jinja2, CSS e JS locais.
- **`app/web.py`** — renderização padronizada, mensagens flash e CSRF.

Fluxo de uma requisição:

```
GET /  →  SessionMiddleware  →  cabeçalhos de segurança  →  dashboard()
       →  render()  →  Jinja2  →  HTML
```

## Sessão e CSRF

Não há autenticação de usuário. A sessão local é usada apenas para:

- token CSRF em todos os formulários POST;
- mensagens flash após redirecionamentos.

Cookies: `sc_session`, `HttpOnly`, `SameSite=Lax`, 8 horas. A chave de assinatura
é aleatória, persistida em `data/secret.key` (0600) e mantém as sessões válidas
após reinício. Nenhuma senha, token de setup ou perfil de acesso é consultado.

## Banco de dados

- PRAGMAs por conexão: `foreign_keys=ON`, `journal_mode=WAL`,
  `synchronous=NORMAL`, `busy_timeout=10000`.
- Migrações rodam no *startup* (`alembic upgrade head`) e são idempotentes.
- Restauração de backup descarta o engine, valida hash/integridade, usa modo de
  manutenção, substitui o banco de forma atômica, recria as conexões e faz
  rollback se a validação final falhar.
- Integridade referencial garantida por FKs e exclusão lógica; registros
  financeiros nunca são apagados.
- Registros de auditoria usam o identificador neutro `local`. Registros antigos
  com outros valores são preservados como dados históricos.

## Interface

- Layout com menu lateral fixo, topbar, conteúdo em painéis e rodapé.
- Breakpoints: 1240 px (KPIs 2 colunas), 1060 px (menu off-canvas), 900 px
  (painéis em coluna), 820 px (finanças 1 coluna), 700 px (tabelas em cartões),
  640 px (KPIs 1 coluna).
- Sem bibliotecas de UI, fontes externas, telemetria ou requisições de terceiros.
- CSP restritiva (`self`), permitindo apenas estilos inline usados nas barras do
  gráfico.
- Painel com dados reais de cadastros, matrículas, financeiro e frequência.
- Recibos em PDF gerados localmente com ReportLab, sem armazenamento externo.
- A página **Sistema** exibe apenas informações locais (endereço de loopback,
  caminhos, versões, uptime e integridade), sem IP de rede ou firewall.

## Segurança local

- Bind fixo em `127.0.0.1`; `SC_HOST` só aceita esse valor.
- Nenhuma regra de firewall, descoberta de IP ou instrução de rede é criada.
- CSRF preservado em todos os POSTs; cookies assinados e `HttpOnly`.
- Cabeçalhos CSP, `X-Frame-Options`, `X-Content-Type-Options` e
  `Referrer-Policy`.
- SQL parametrizado pelo SQLAlchemy.
- Exclusão lógica; FKs restritivas; auditoria com identificador `local`.
- O hash de senha legado, se existir em banco antigo, permanece inerte e nunca é
  consultado.

## Implantação local

```
C:\Program Files\SistemaCursos\        executável + recursos (somente leitura)
C:\ProgramData\SistemaCursos\
    sistema.db
    backups\
        automaticos\
        manuais\
        history.jsonl
        events.jsonl
    logs\
    temp\
    secret.key
    config.json
```

Backups usam `Connection.backup()` do SQLite e são validados com SHA-256 e
`PRAGMA integrity_check`. O histórico operacional fica fora do banco para
sobreviver à restauração. A restauração usa modo de manutenção, backup de
segurança, substituição atômica e rollback.

O launcher `SistemaCursos.exe` inicia um único worker Uvicorn em `127.0.0.1`,
confirma `/healthz` e a identidade do SistemaCursos, abre o navegador uma única
vez quando o servidor está pronto, detecta porta ocupada, evita segunda instância
e encerra com Ctrl+C. O build usa `PyInstaller --onedir` e instalador NSIS 3.13
(Zlib, sem plugins de terceiros); a aplicação fica em `Program Files` e os dados
em `ProgramData`. A versão 0.1.0 foi concluída e instalada com sucesso em
ambiente Windows de destino. Executáveis, instaladores e pacotes de entrega são
gerados localmente e não fazem parte do repositório.
