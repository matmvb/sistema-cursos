# Contribuindo com o SistemaCursos

Obrigado pelo interesse no projeto. Antes de contribuir, leia este documento e a
documentação técnica em [`docs/`](docs/).

## 1. Licença e direitos autorais

Este repositório **não possui arquivo `LICENSE` e não concede uma licença de
código aberto**. A publicação do código não autoriza reutilização, modificação
ou redistribuição além do permitido pela legislação aplicável e pelos direitos
autorais dos respectivos titulares.

Ao propor uma contribuição, não presuma que ela será incorporada sob MIT, GPL,
Apache ou outra licença. Qualquer definição de licenciamento depende de
autorização dos titulares. Preserve avisos de direitos autorais e licenças de
terceiros existentes.

## 2. O que pode ser contribuído

- Correções de bugs e melhorias de qualidade com testes.
- Documentação, desde que baseada em comportamento verificado.
- Testes adicionais com dados fictícios e isolados.
- Melhorias de acessibilidade, desempenho ou manutenção sem alterar o modelo de
  operação local.

Antes de mudanças maiores em regras de negócio, banco, migrações, arquitetura
ou segurança, abra uma issue para discussão.

## 3. Regras do projeto

- O sistema é individual, offline, local e sem autenticação por design.
- O servidor deve permanecer restrito a `127.0.0.1`.
- Não reintroduza login, perfis, acesso LAN, firewall ou dependência de nuvem.
- Valores monetários usam centavos (`INTEGER`); não use `float` em dinheiro.
- Não apague registros financeiros; correções usam estorno auditado.
- Exclusão de pessoas e cadastros é lógica.
- Não altere migrações já existentes; crie uma nova revisão.
- Não inclua dados reais, senhas, tokens, chaves, `.env`, bancos, backups, logs,
  binários, instaladores, pacotes de entrega ou arquivos de ambiente local.
- Não adicione dependências desnecessárias; atualize os arquivos de requisitos
  com versões fixadas quando necessário.

## 4. Ambiente de desenvolvimento

Siga [`docs/DEVELOPMENT.md`](docs/DEVELOPMENT.md):

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements-dev.txt
.venv/bin/python run.py
```

## 5. Antes de enviar uma alteração

Execute:

```bash
.venv/bin/python -m pytest
.venv/bin/ruff check app tests scripts run.py launcher.py build/windows/build_checks.py
SC_DATA_DIR=/tmp/sistemacursos-alembic .venv/bin/python -m alembic check
```

Verifique também:

- `git status` e `git diff` não incluem arquivos ignorados, dados ou segredos;
- a documentação afetada foi atualizada;
- nenhum binário, banco, backup ou snapshot foi adicionado ao Git;
- o comportamento local, offline e sem login foi preservado.

## 6. Commits e pull requests

- Use commits pequenos e com mensagem objetiva, por exemplo:
  `fix: corrige validação de matrícula`, `test: adiciona caso de backup`,
  `docs: atualiza guia de instalação`.
- Descreva no pull request o problema, a solução, os testes executados e
  limitações conhecidas.
- Não faça force push em branches compartilhados.
- Não crie tags, releases ou publicação de binários sem autorização explícita.
- Vulnerabilidades devem seguir [`docs/SECURITY.md`](docs/SECURITY.md), sem
  exposição pública de dados sensíveis.
