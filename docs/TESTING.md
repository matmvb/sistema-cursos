# Testes e qualidade

Este documento resume como testar o SistemaCursos em desenvolvimento. A suíte
automatizada está em `tests/` e usa `pytest` com banco SQLite isolado por teste e
dados fictícios.

## 1. Executar a suíte

```bash
.venv/bin/python -m pytest
```

Estado documentado da versão 0.1.0: **283 testes aprovados**.

Os testes cobrem, entre outros:

- acesso exclusivamente local em `127.0.0.1:8000`, sem rotas de autenticação;
- CSRF, sessão local e cabeçalhos de segurança;
- CRUD de responsáveis, alunos, professores, cursos, turmas e vínculos;
- matrículas, capacidade, situações, transferências e histórico;
- geração de mensalidades, pagamentos, estornos, saldos, recibos e relatórios;
- frequência, presenças, faltas justificadas e histórico;
- backup manual/automático, integridade, retenção, restauração e rollback;
- migrações Alembic e saúde do banco;
- launcher, porta ocupada, segunda instância, lock e encerramento;
- validação dos artefatos de build e contrato dos scripts Windows.

Os dados usados nos testes são fictícios (`example.com`, nomes e documentos de
teste). Não utilize dados reais de alunos, responsáveis ou pagamentos em testes.

## 2. Lint e formatação

```bash
.venv/bin/ruff check app tests scripts run.py launcher.py build/windows/build_checks.py
```

Configuração em `pyproject.toml`: Python 3.12, linhas de até 100 caracteres,
regras `E4`, `E7`, `E9`, `F`, `I` e `UP`.

## 3. Migrações

Em um diretório descartável:

```bash
rm -rf /tmp/sistemacursos-alembic
mkdir -p /tmp/sistemacursos-alembic
SC_DATA_DIR=/tmp/sistemacursos-alembic .venv/bin/python -m alembic upgrade head
SC_DATA_DIR=/tmp/sistemacursos-alembic .venv/bin/python -m alembic check
```

Resultado esperado: revisão `0005_attendance` e ausência de novas operações de
autogenerate. Nunca aponte os testes para o banco real de uso.

## 4. Verificação dos artefatos de build

Quando existirem artefatos gerados localmente em `dist/`:

```bash
.venv/bin/python build/windows/build_checks.py \
  --exe dist/SistemaCursos/SistemaCursos.exe \
  --installer dist/installer/SistemaCursos-Setup-0.1.0.exe
```

O script apenas verifica existência e tamanho mínimo dos artefatos; não substitui
a validação manual no Windows.

## 5. Testes manuais em Windows

A automação principal roda em Linux. A validação do executável e do instalador
deve ser feita em Windows x64, com dados fictícios e descartáveis:

- instalação limpa em `C:\Program Files\SistemaCursos`;
- criação e permissões de `C:\ProgramData\SistemaCursos`;
- atalhos no menu Iniciar e atalho opcional da área de trabalho;
- primeira execução, `/healthz` com revisão `0005_attendance`;
- abertura do navegador somente após prontidão;
- páginas, cadastros, matrículas, financeiro, frequência e relatórios PDF/XLSX;
- backup manual, verificação, restauração e persistência após reiniciar;
- atualização, desinstalação preservando dados e reinstalação;
- remoção explícita de dados com confirmação `APAGAR`;
- isolamento em `127.0.0.1:8000` e ausência de regras de firewall criadas.

## 6. Limitações conhecidas

- O repositório não inclui workflow de CI; as verificações são executadas
  localmente.
- Não há teste visual automatizado em navegador real.
- Windows 10 não foi validado separadamente; a referência validada é Windows 11
  x64.
- O fechamento pelo “X” do console não foi validado; use Ctrl+C.
- Executável e instalador não são assinados digitalmente.
- A validação descrita não substitui a homologação no equipamento de destino
  quando houver mudanças de binário, sistema operacional ou dados.
