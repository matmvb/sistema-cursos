# Banco de dados

## Tecnologia e configuração

- SQLite 3, arquivo `sistema.db` em `SC_DATA_DIR` (disco local).
- SQLAlchemy 2.x + Alembic; migrações em `app/database/migrations/versions`.
- PRAGMAs aplicados em toda conexão:

| PRAGMA | Valor | Efeito |
|---|---|---|
| `foreign_keys` | `ON` | integridade referencial |
| `journal_mode` | `WAL` | leitura concorrente com escrita |
| `synchronous` | `NORMAL` | equilíbrio entre segurança e desempenho |
| `busy_timeout` | `10000` | espera por lock em vez de falhar imediatamente |

Engine com `check_same_thread=False` e uma sessão por requisição.

## Revisão atual: `0005_attendance`

1. `0001_foundation` — `app_settings`, `audit_log`.
2. `0002_registry` — `guardians`, `students`, `student_guardians`, `teachers`,
   `courses`, `classes`.
3. `0003_enrollments` — `enrollments`, `enrollment_history`.
4. `0004_finance` — `invoices`, `payments`, `payment_reversals`,
   `receipt_sequence`, `receipts`.
5. `0005_attendance` — `attendance_sessions`, `attendance_records`,
   `attendance_history`, `enrollment_class_periods`, `enrollment_status_periods`.

## Inventário de tabelas

- **20 modelos ORM/tabelas de domínio** (`__tablename__`).
- **21 tabelas físicas** no banco migrado: as 20 acima mais
  `alembic_version`.
- **Associativa:** `student_guardians` (N:N entre alunos e responsáveis).
- **Auxiliares:** `app_settings`, `audit_log` e `receipt_sequence`.
- **Histórico/períodos:** `enrollment_history`, `enrollment_class_periods`,
  `enrollment_status_periods`, `attendance_history`.
- **Domínio:** `guardians`, `students`, `teachers`, `courses`, `classes`,
  `enrollments`, `invoices`, `payments`, `payment_reversals`, `receipts`,
  `attendance_sessions` e `attendance_records`.

### `app_settings`

| Coluna | Tipo | Regra |
|---|---|---|
| `key` | VARCHAR(120) | PK |
| `value` | TEXT | nullable |
| `updated_at` | DATETIME | default/atualização automática |

Chaves em uso: `institution.name`, `institution.document`, `institution.address`,
`institution.phone` e `institution.email`. Chaves legadas `auth.password_hash` e
`auth.password_updated_at`, se existirem, permanecem inertes e não são lidas.

### `audit_log`

| Coluna | Tipo | Regra |
|---|---|---|
| `id` | INTEGER | PK |
| `created_at` | DATETIME | indexado |
| `actor` | VARCHAR(60) | `local` em novos registros; antigos preservados |
| `action` | VARCHAR(80) | ex.: `student.update` |
| `entity` | VARCHAR(80) | entidade |
| `entity_id` | VARCHAR(80) | id afetado |
| `details` | TEXT | JSON (campos alterados/vínculos) |
| `ip_address` | VARCHAR(45) | IP do cliente |

### `guardians`

`id`, `name` (150, obrigatório), `cpf` (11, único), `rg`, `birth_date`,
`phone_primary`, `phone_secondary`, `whatsapp`, `email`, `cep`, `street`,
`number`, `complement`, `district`, `city`, `state`, `notes`, `active`,
`created_at`, `updated_at`.

### `students`

`id`, `name`, `cpf` (único), `birth_date` (obrigatório), `phone`, `email`,
endereço (`cep`, `street`, `number`, `complement`, `district`, `city`, `state`),
`notes`, `active`, `created_at`, `updated_at`.

### `student_guardians`

| Coluna | Regra |
|---|---|
| `student_id` | FK `students(id)` ON DELETE RESTRICT |
| `guardian_id` | FK `guardians(id)` ON DELETE RESTRICT |
| `is_financial` | BOOLEAN, default 0 |
| `created_at` | DATETIME |

- PK composta (`student_id`, `guardian_id`).
- Índice `ix_student_guardians_guardian_id`.
- **Índice único parcial** `uq_student_guardians_financial` em `student_id`
  quando `is_financial = 1`: garante no banco no máximo um responsável financeiro
  por aluno.

### `teachers`

`id`, `name`, `phone`, `email`, `notes`, `active`, timestamps.

### `courses`

`id`, `name` (120, `COLLATE NOCASE`, **UNIQUE**), `description`,
`workload_hours`, `duration_months`, `default_price_cents` (INTEGER, default 0),
`active`, timestamps.

- Checks: valor ≥ 0, carga horária ≥ 0, duração ≥ 0.

### `classes`

`id`, `name` (100), `course_id` (FK RESTRICT), `teacher_id` (FK RESTRICT,
nullable), `weekdays` (bitmask), `start_time`, `end_time`, `start_date`,
`end_date`, `capacity`, `notes`, `active`, timestamps.

- Checks: `capacity > 0`; `end_time > start_time`; `weekdays > 0`;
  `end_date >= start_date` quando ambas existem.
- Índices em `course_id` e `teacher_id`.

### `enrollments`

`id`, `student_id` (FK RESTRICT), `course_id` (FK RESTRICT), `class_id`
(FK RESTRICT), `enrollment_date`, `start_date`, `contracted_value_cents`,
`discount_type` (`fixed`/`percent`), `discount_percent_bp`, `discount_cents`,
`final_value_cents`, `due_day`, `status`, `notes`, timestamps.

- Checks: contratado ≥ 0; desconto ≥ 0;
  `final_value_cents = contracted_value_cents − discount_cents`;
  `discount_percent_bp` entre 0 e 10000 e presente apenas no tipo percentual;
  vencimento 1–31; situação em `active/suspended/cancelled/completed`.
- Índices em `student_id`, `class_id` e `status`.
- **Índice único parcial** `uq_enrollments_active_student_class` em
  (`student_id`, `class_id`) quando `status = 'active'`: impede duplicidade ativa.
- Somente `active` ocupa vaga; a ocupação é calculada por contagem, sem coluna
  redundante.

### `enrollment_history`

`id`, `enrollment_id` (FK RESTRICT), `changed_at`, `source`
(`create/update/status/transfer`), `from_status`, `to_status`, `justification`,
`changes` (JSON com rótulos e valores anterior/posterior), `actor`, `ip_address`.

- Índice (`enrollment_id`, `changed_at`).
- Sem rotas de edição/exclusão; histórico somente inclusão.
- Toda operação relevante grava também em `audit_log`.

### `invoices`

`id`, `enrollment_id` (FK RESTRICT), `student_id` (FK RESTRICT), `competence`
(`YYYY-MM`), `description`, `original_value_cents`, `discount_type`,
`discount_percent_bp`, `discount_cents`, `total_cents`, `due_date`,
`generated_at`, `notes`.

- Snapshot dos valores da matrícula no momento da geração.
- Check: `total = original − desconto`; tipos/percentual consistentes;
  competência no formato `YYYY-MM`; total/desconto não negativos.
- **UNIQUE(enrollment_id, competence)** garante idempotência.
- Índices em vencimento, competência e aluno.
- Situação não é coluna: calculada por pagamentos, estornos e vencimento.

### `payments`

`id`, `invoice_id` (FK RESTRICT), `amount_cents` (>0), `payment_date`, `method`
(`pix/cash/debit/credit/transfer/other`), `notes`, `created_at`, `actor`,
`ip_address`.

- Índices por cobrança/data e por data.
- Nunca é apagado; correção por estorno.

### `payment_reversals`

`id`, `payment_id` (FK RESTRICT, **UNIQUE**), `amount_cents`, `reversal_date`,
`reason` (obrigatório), `created_at`, `actor`, `ip_address`.

- Estorno integral nesta versão; unique impede duplicidade.
- O recibo do pagamento é cancelado junto, com auditoria.

### `receipt_sequence`

Linha única `id=1`, `last_number`. Inicializada em zero na migração; incrementada
na mesma transação do pagamento. Nunca retrocede.

### `receipts`

`id`, `number` (unique), `payment_id` (unique, FK RESTRICT), `invoice_id`
(FK RESTRICT), `issued_at`, snapshots da instituição/aluno/responsável,
competência, descrição, valor, data, forma de pagamento, `cancelled_at`,
`cancellation_reason`, `cancelled_by`, `cancelled_ip`.

- Snapshot imutável; alterações cadastrais não reescrevem recibos.
- Cancelamento lógico com motivo/auditoria; número não reutilizado.
- PDF gerado sob demanda com ReportLab, sem armazenar arquivo.

### `attendance_sessions`

`id`, `class_id` (FK RESTRICT), `date`, `start_time`, `end_time`, `description`,
`notes`, `status` (`scheduled`/`held`/`cancelled`), timestamps.

- Check: situação válida; `end_time > start_time` quando ambos existem.
- **UNIQUE(`class_id`, `date`, `start_time`)** impede aula duplicada da turma na
  mesma data/horário (aulas sem horário usam `start_time = NULL`).
- Índices por (`class_id`, `date`), `date` e `status`.

### `attendance_records`

`id`, `session_id` (FK RESTRICT), `enrollment_id` (FK RESTRICT), `student_id`
(FK RESTRICT), `status` (`present`/`absent`/`justified`), `notes`, `recorded_at`,
`updated_at`, `recorded_by`, `ip_address`.

- **UNIQUE(`session_id`, `student_id`)**: no máximo um registro por aluno/aula.
- Índices por (`session_id`, `status`), `student_id` e `enrollment_id`.
- Nunca há exclusão física; correções geram histórico.

### `attendance_history`

`id`, `attendance_id` (FK RESTRICT), `session_id`, `student_id`, `source`
(`create`/`correction`), `previous_status`, `new_status`, `previous_notes`,
`new_notes`, `justification`, `changed_at`, `actor`, `ip_address`.

- Checks de situações e origem; somente inclusão, sem rotas de edição/exclusão.
- Índices por `attendance_id` e (`student_id`, `changed_at`).

### `enrollment_class_periods`

`id`, `enrollment_id` (FK RESTRICT), `class_id` (FK RESTRICT), `valid_from`,
`valid_to` (nullable = período aberto).

- Vigência do vínculo da matrícula com a turma.
- Índices por (`class_id`, `valid_from`, `valid_to`) e
  (`enrollment_id`, `valid_from`).
- Transferência fecha o período anterior (`valid_to = data − 1`) e abre outro.

### `enrollment_status_periods`

`id`, `enrollment_id` (FK RESTRICT), `status`
(`active`/`suspended`/`cancelled`/`completed`), `valid_from`, `valid_to`
(nullable = período aberto).

- Vigência da situação da matrícula; usada na elegibilidade histórica.
- Índices por (`enrollment_id`, `valid_from`) e
  (`status`, `valid_from`, `valid_to`).
- Mudanças de situação usam a data local (`America/Sao_Paulo`) da operação.

## Convenções

- Datas ISO no banco, `DD/MM/AAAA` na interface.
- Dinheiro em **centavos (INTEGER)**; nenhum `FLOAT`/`REAL`.
- Exclusão lógica (`active = 0`); não há `DELETE` de pessoas/cadastros.
- FKs com `ON DELETE RESTRICT` impedem remoção física acidental.
- Operações de cadastro geram `audit_log` na mesma transação.

## Schema atual

Nenhuma tabela pendente. O histórico de backups é mantido em
`backups/history.jsonl` e `backups/events.jsonl`, fora do banco, para sobreviver à
restauração. O banco principal permanece na revisão `0005_attendance`.

## Migrações e evolução

- `alembic upgrade head` roda no startup e é idempotente.
- `env.py` lê a URL de `app.core.config` (respeita `SC_DATA_DIR`).
- `render_as_batch=True` e `compare_type=True` habilitados.
- `alembic check` executado após a Etapa 3: **sem divergência** entre modelos e
  migrações (revisão única `0005_attendance`).
- Testes automatizados criam bancos em `0001`/`0002`/`0003`/`0004`, inserem dados
  das etapas anteriores, aplicam `0005` e confirmam dados, tabelas e
  `PRAGMA integrity_check = ok`.
- O backfill de `0005` cria um período de turma e um de situação por matrícula
  existente, usando `start_date`, `class_id` e `status` atuais; não reconstrói
  transferências/status anteriores à Etapa 6.
- Atualização de produção: parar → backup → substituir arquivos → migrar →
  iniciar → `/healthz`.

## Integridade e backup

- Backup consistente via API `sqlite3.Connection.backup()` (Etapa 8), inclusive
  com WAL ativo.
- Validação por tamanho, SHA-256, `PRAGMA integrity_check`,
  `PRAGMA foreign_key_check`, tabelas esperadas e revisão Alembic.
- Retenção padrão de 30 dias para backups automáticos; último backup válido nunca
  é removido.
- Histórico e eventos em `backups/history.jsonl` e `backups/events.jsonl`, fora do
  banco, para sobreviver à restauração.
- Restauração com backup de segurança, modo de manutenção, substituição atômica e
  rollback; detalhes em `docs/BACKUP.md`.
- `GET /healthz` e `scripts/diagnose.py` verificam conexão e revisão do schema.
