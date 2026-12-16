# Backup, restauração e segurança — referência técnica

## Objetivo

Proteger o banco SQLite local contra falhas, corrupção, atualizações e erros
operacionais, com backup consistente, validação de integridade, retenção,
histórico, restauração controlada e rollback.

## Estrutura de armazenamento

Em produção Windows:

```text
C:\Program Files\SistemaCursos\          executável e recursos (somente leitura)
C:\ProgramData\SistemaCursos\
├── sistema.db
├── backups\
│   ├── automaticos\
│   ├── manuais\
│   ├── history.jsonl
│   └── events.jsonl
├── logs\
├── temp\
└── secret.key
```

No desenvolvimento Linux, a raiz é `SC_DATA_DIR` (por padrão `./data`). Os
diretórios `backups/automaticos`, `backups/manuais`, `logs` e `temp` são criados
na inicialização. Nenhum caminho depende do diretório atual de execução.

O arquivo `config.json` permanece reservado para as configurações completas da
implantação; nesta etapa, as opções operacionais são validadas por variáveis
`SC_*` e pelos dados persistidos no banco.

## Backup automático

- Frequência diária.
- Horário padrão: **23:00** em `America/Sao_Paulo`.
- Retenção de **30 dias**.
- Destino: `backups/automaticos`.
- Pode ser ajustado por `SC_BACKUP_HOUR`, `SC_BACKUP_MINUTE`,
  `SC_BACKUP_RETENTION_DAYS`, `SC_BACKUP_SCHEDULER_ENABLED`,
  `SC_BACKUP_CHECK_INTERVAL_SECONDS` e `SC_BACKUP_MIN_INTERVAL_SECONDS`.

O agendador é um único thread no processo do servidor. Um lock impede execuções
simultâneas. Se o servidor estiver desligado no horário, a próxima inicialização
identifica a execução perdida e gera um **backup de recuperação** uma única vez,
sem duplicar o backup do dia. Falhas são registradas e novas tentativas respeitam
um intervalo mínimo para evitar repetição excessiva.

## Backup manual

Rota local `/backup`, com formulário CSRF em `/backup/manual`. Permite
descrição de até 200 caracteres, grava no diretório `manuais`, exibe o resultado
e registra a operação no histórico e nos eventos.

## Consistência e integridade

O backup é gerado exclusivamente com a API `sqlite3.Connection.backup()`, que
produz uma cópia consistente mesmo com o banco em WAL e com operações em
andamento. Não há cópia direta do arquivo ativo.

Fluxo:

1. Verificar banco principal, espaço livre e diretórios.
2. Criar arquivo temporário no mesmo volume.
3. Copiar via `Connection.backup()`.
4. Verificar tamanho.
5. Calcular SHA-256.
6. Abrir em modo somente leitura.
7. Executar `PRAGMA integrity_check` e `PRAGMA foreign_key_check`.
8. Confirmar tabelas esperadas e revisão Alembic compatível.
9. Substituir o nome temporário pelo nome definitivo de forma atômica.
10. Registrar tamanho, hash, integridade, revisão, duração e status.

Se qualquer etapa falhar, o arquivo temporário é removido, o backup é registrado
como `failed` e os backups anteriores são preservados. Arquivos inválidos não são
apresentados como restauráveis.

## Histórico e eventos

O histórico é gravado em `backups/history.jsonl`, fora do banco principal, para
sobreviver à restauração. Cada linha contém:

- identificador;
- tipo (`automatic`, `manual`, `safety`);
- data/hora;
- descrição;
- nome relativo do arquivo;
- tamanho;
- SHA-256;
- integridade;
- revisão do schema;
- status (`valid`, `invalid`, `failed`);
- erro, quando houver;
- duração;
- data de verificação;
- data de remoção pela retenção.

As operações são registradas em `backups/events.jsonl` com data/hora, evento,
resultado, detalhe, identificador, operador e IP. Também são gravadas entradas em
`audit_log` quando o banco está disponível. O histórico de backup não contém
senhas, tokens ou cookies.

## Retenção

- Aplica-se aos backups **automáticos** com mais de 30 dias.
- Backups manuais e de segurança não são removidos automaticamente.
- O último backup válido disponível nunca é removido.
- Arquivos inválidos não são apagados silenciosamente.
- Remoções bem-sucedidas e falhas de remoção são registradas.
- A retenção usa a data registrada no histórico, não o nome do arquivo.
- A retenção não executa durante manutenção/restauração.

## Restauração

Fluxo protegido em `/backup/{id}/restaurar`:

1. Acesso local ao sistema, sem autenticação.
2. Confirmação explícita digitando `RESTAURAR`.
3. CSRF validado.
4. Conferência de existência, hash e integridade do arquivo.
5. Compatibilidade de estrutura e revisão Alembic.
6. Backup de segurança do banco atual (`safety`).
7. Entrada em modo de manutenção.
8. Bloqueio de novas requisições e de backups concorrentes.
9. Fechamento do engine e preservação do banco/WAL/SHM atuais.
10. Cópia do backup para arquivo temporário e nova validação.
11. Substituição atômica do banco.
12. Reabertura do engine, migrações e validação final.
13. Remoção do banco antigo somente após sucesso.
14. Saída da manutenção e registro de auditoria.

Se qualquer etapa falhar após a substituição, o banco anterior e os arquivos
WAL/SHM são restaurados. Se o rollback também falhar, o sistema permanece em
manutenção e não libera operações sobre um banco possivelmente inconsistente.

## Concorrência e manutenção

- Um lock impede duas restaurações simultâneas.
- `backup_lock` serializa geração de backup, retenção e restauração.
- Durante a manutenção, novas páginas e escritas recebem HTTP 503.
- `/healthz` e arquivos estáticos continuam disponíveis.
- Backups manuais/automáticos são recusados durante manutenção.
- A restauração valida o banco antes de liberar o sistema.

## Segurança

- Todas as rotas são locais e usam CSRF nos POSTs.
- POSTs de backup, verificação e restauração exigem CSRF.
- Nenhum arquivo de backup é exposto por URL pública.
- Nomes de arquivo são gerados pelo servidor; não há download arbitrário.
- Caminhos são resolvidos dentro do diretório de backups, com bloqueio de
  travessia (`..`), caminhos absolutos e extensões diferentes de `.db`.
- Backup, histórico e eventos recebem permissão `0600` no Linux quando possível.
- O arquivo `.db` é autocontido; sidecars temporários `-wal`/`-shm` são removidos
  após a geração e a validação.
- Logs não registram cookies, tokens CSRF ou o segredo de sessão.
- Cookies continuam `HttpOnly`, `SameSite=Lax`, assinados e com expiração; `Secure`
  permanece configurável para HTTPS.
- Configurações de backup são validadas na inicialização.

## Limitações

1. O histórico é baseado em arquivo JSONL, não em tabela do banco, para sobreviver
   à restauração. A decisão está documentada em vez de criar uma migração apenas
   para histórico.
2. A retenção automática remove somente backups automáticos; backups manuais
   precisam ser gerenciados pelo operador.
3. Não há envio automático para mídia externa, nuvem, e-mail ou armazenamento
   remoto.
4. A restauração substitui o banco inteiro; não há restauração parcial por tabela.
5. O agendador depende do processo do servidor estar em execução; a recuperação
   cobre a próxima inicialização.
6. O backup e a restauração foram validados em ambiente Windows isolado com
   dados descartáveis e preservados na versão 0.1.0 instalada. Windows 10 não foi
   validado separadamente.
