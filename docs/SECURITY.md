# Segurança e privacidade

O SistemaCursos foi projetado para uso individual em um único computador
Windows, com acesso local pelo navegador. Este documento registra o modelo de
segurança atual e as práticas esperadas para desenvolvimento e uso.

## 1. Modelo de operação

- O servidor escuta exclusivamente em `127.0.0.1:8000`. `SC_HOST` só aceita
  `127.0.0.1`; não há bind em `0.0.0.0`, interface LAN ou internet.
- Não há autenticação, login, perfis de usuário ou token de configuração por
  decisão de arquitetura para uso individual local.
- Não há dependência de serviços externos, CDN, telemetria ou chamadas de rede
  durante o uso normal.
- O instalador não cria regras de firewall nem configurações de rede.
- A sessão local é usada apenas para proteção CSRF e mensagens flash.

A ausência de autenticação significa que qualquer processo ou usuário com
acesso ao computador e à porta local pode usar a aplicação. Não exponha o
serviço fora de loopback nem compartilhe a sessão com outras pessoas.

## 2. Proteções implementadas

- Token CSRF em todos os formulários POST.
- Cookie de sessão assinado, `HttpOnly` e `SameSite=Lax`, com expiração
  configurável (padrão de 8 horas).
- Cabeçalhos de segurança: CSP restritiva, `X-Frame-Options`,
  `X-Content-Type-Options`, `Referrer-Policy` e `Permissions-Policy`.
- Consultas SQL parametrizadas via SQLAlchemy.
- Validação de entrada com Pydantic nos cadastros.
- Exclusão lógica de pessoas/cadastros e integridade referencial no SQLite.
- Registros financeiros não são apagados; correções usam estorno auditado.
- Trilha de auditoria local com identificador neutro `local`.
- Restauração de backup em modo de manutenção, com validação de hash,
  integridade SQLite e backup de segurança antes da substituição.
- Caminhos de backup resolvidos dentro do diretório permitido, bloqueando
  travessia e extensões não esperadas.

## 3. Dados e segredos

- Em produção, os dados ficam em `%PROGRAMDATA%\SistemaCursos` e o programa em
  `C:\Program Files\SistemaCursos`.
- O banco SQLite (`sistema.db`), backups, logs, configurações e `secret.key`
  podem conter dados pessoais e informações operacionais.
- `secret.key` protege apenas a sessão local/CSRF; não é a senha de um usuário,
  mas não deve ser publicado.
- Os arquivos SQLite não são criptografados pela aplicação; a proteção depende
  das permissões do Windows e do controle físico do computador.
- Nunca versione bancos, backups, logs, `.env`, chaves, tokens, dados reais ou
  evidências com dados pessoais.
- Não anexe bancos completos, `secret.key`, backups ou logs sem revisão em
  issues, pull requests ou relatórios públicos.

## 4. Práticas para desenvolvimento

- Use somente dados fictícios em testes e exemplos.
- Não registre segredos, tokens CSRF, cookies ou dados pessoais em logs.
- Não adicione dependências desnecessárias; mantenha versões fixadas em
  `requirements*.txt`.
- Não reintroduza login, perfis, acesso LAN, firewall ou bind externo sem
  decisão explícita de arquitetura.
- Mantenha o `.gitignore` atualizado e confira `git status` antes de commits.
- Revise dependências de terceiros e preserve seus avisos de licença.

## 5. Relato de vulnerabilidades

Não abra uma issue pública com detalhes sensíveis, dados pessoais, bancos,
backups ou credenciais. Se o repositório no GitHub oferecer relato privado de
vulnerabilidades, utilize esse canal; caso contrário, descreva o problema de
forma sanitizada e aguarde orientação do mantenedor para o envio de evidências
seguras.

## 6. Limitações conhecidas

- Executável e instalador não possuem assinatura digital; o Windows pode exibir
  alertas do SmartScreen ou do antivírus.
- Windows 10 não foi validado separadamente.
- Não há criptografia de dados em repouso além dos controles do sistema
  operacional.
- Não há serviço Windows dedicado; o encerramento recomendado é Ctrl+C.
- O fechamento pelo “X” do console não foi validado.
- A remoção permanente de dados exige ação explícita e é irreversível.
