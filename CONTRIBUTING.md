# Contribuindo com o SistemaCursos

O SistemaCursos é um projeto individual em estágio funcional concluído. Este
documento resume como relatar problemas, propor alterações e manter o código
consistente com o restante do projeto.

## Licença e direitos autorais

O repositório não possui arquivo `LICENSE` e não concede uma licença de código
aberto. A publicação do código não autoriza reutilização, modificação ou
redistribuição além do permitido pela legislação aplicável e pelos direitos
autorais dos respectivos titulares. Preserve avisos de direitos autorais e
licenças de terceiros existentes.

## Antes de abrir uma issue ou pull request

- Verifique se o assunto já foi discutido em outra issue.
- Descreva o comportamento observado, o comportamento esperado e os passos para
  reproduzir.
- Não anexe bancos `sistema.db`, backups, logs completos, arquivos `secret.key`
  ou dados reais de alunos, responsáveis e pagamentos. Use dados fictícios.
- Para mudanças em regras de negócio, banco, migrações, arquitetura ou
  segurança, abra uma issue antes de implementar.

## Regras do projeto

- O sistema é individual, offline, local e sem autenticação por design.
- O servidor deve permanecer restrito a `127.0.0.1`.
- Não reintroduza login, perfis, acesso LAN, firewall ou dependência de nuvem.
- Valores monetários usam centavos (`INTEGER`), sem `float`.
- Registros financeiros não são apagados; correções usam estorno auditado.
- Exclusão de pessoas e cadastros é lógica.
- Não altere migrações existentes; crie uma nova revisão.
- Não adicione dependências desnecessárias; mantenha versões fixas em
  `requirements*.txt`.

## Desenvolvimento e validação

O ambiente está descrito em [`docs/DEVELOPMENT.md`](docs/DEVELOPMENT.md):

```bash
python3 -m venv .venv
.venv/bin/python -m pip install --upgrade pip
.venv/bin/python -m pip install -r requirements-dev.txt
.venv/bin/python run.py
```

Antes de enviar uma alteração, execute:

```bash
.venv/bin/python -m pytest
.venv/bin/ruff check app tests scripts run.py launcher.py build/windows/build_checks.py
```

Para validar migrações, use um diretório descartável:

```bash
SC_DATA_DIR=/tmp/sistemacursos-alembic .venv/bin/python -m alembic check
```

Confira também `git status` e `git diff` para garantir que nenhum arquivo
ignorado, binário, banco, backup, log ou segredo será enviado.

## Commits e pull requests

- Faça commits pequenos, com mensagens objetivas como `fix: corrige validação de
  matrícula`, `test: adiciona caso de restauração` ou `docs: ajusta guia de
  instalação`.
- Explique no pull request o problema, a solução, os testes executados e as
  limitações conhecidas.
- Não faça force push em branches compartilhados.
- Não crie tags, releases ou publicação de binários sem autorização explícita.
- Vulnerabilidades seguem [`docs/SECURITY.md`](docs/SECURITY.md), sem exposição
  pública de dados sensíveis.
