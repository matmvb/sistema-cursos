# Backup e restauração — Guia do usuário

Este guia explica como proteger os dados do Sistema de Gestão de Cursos, gerar
backups, restaurar um backup e transferir os dados para outro computador.

## 1. Onde ficam os dados

- Programa: `C:\Program Files\SistemaCursos`.
- Dados e banco: `C:\ProgramData\SistemaCursos\sistema.db`.
- Backups automáticos: `C:\ProgramData\SistemaCursos\backups\automaticos`.
- Backups manuais e de segurança:
  `C:\ProgramData\SistemaCursos\backups\manuais`.
- Histórico de backups: `C:\ProgramData\SistemaCursos\backups\history.jsonl`.
- Eventos de backup: `C:\ProgramData\SistemaCursos\backups\events.jsonl`.

O banco de dados é um único arquivo SQLite local, protegido por backup
consistente. A pasta de dados nunca fica dentro de `Program Files`.

## 2. Backup automático

- O sistema gera um backup automático todos os dias às 23h (horário de Brasília).
- Se o computador estiver desligado nesse horário, o sistema recupera a execução
  na próxima inicialização, uma única vez por dia.
- Os backups automáticos com mais de 30 dias são removidos automaticamente.
- Backups manuais e de segurança não são removidos automaticamente.
- O último backup válido nunca é removido.

## 3. Gerar backup manual

1. Abra o sistema e clique em **Backup** no menu lateral.
2. Escreva uma descrição, por exemplo “Antes de atualizar”.
3. Clique em **Gerar backup manual**.
4. Aguarde a mensagem de sucesso.
5. O arquivo `.db` ficará em
   `C:\ProgramData\SistemaCursos\backups\manuais`.

Recomenda-se gerar um backup manual:

- antes de atualizar ou reinstalar o programa;
- antes de restaurar outro backup;
- antes de alterar muitos dados;
- periodicamente, como rotina de segurança.

## 4. Verificar um backup

1. Abra **Backup**.
2. Localize o backup na lista.
3. Clique em **Verificar**.
4. O sistema recalcula o SHA-256 e confere a integridade do banco.
5. O resultado aparece na tela e nas operações recentes.

Verifique o backup antes de restaurar e antes de atualizar o sistema.

## 5. Restaurar um backup

**Atenção:** a restauração substitui todos os dados atuais pelos dados do backup
escolhido. Se precisar preservar o estado atual, gere um backup manual antes.

1. Abra **Backup** e clique em **Restaurar** no backup desejado.
2. Confira data, tipo e situação.
3. Digite exatamente `RESTAURAR`.
4. Clique em **Restaurar dados**.
5. Aguarde. O sistema cria um backup de segurança do banco atual, entra em
   manutenção, substitui o banco e valida o resultado.
6. Se algo falhar após a substituição, o sistema tenta restaurar automaticamente
   o banco anterior.
7. Ao terminar, confira painel, cadastros, matrículas, financeiro, frequência e
   relatórios.

Não desligue o computador nem feche a janela de controle durante a restauração.

## 6. Copiar backups para fora do computador

1. Abra `C:\ProgramData\SistemaCursos\backups`.
2. Copie as pastas `automaticos` e `manuais` para um pen drive, HD externo ou
   pasta de backup da instituição.
3. Faça isso periodicamente e guarde uma cópia em local diferente do computador.

O sistema não envia backups para nuvem, internet, e-mail ou unidade externa
automaticamente. Essa cópia externa é responsabilidade do operador.

## 7. Transferir os dados para outro computador

Para transferir o banco, backups, logs e configurações para outro computador
Windows:

1. No computador atual, feche o SistemaCursos com **Ctrl+C** e aguarde o
   encerramento completo.
2. Copie a pasta inteira `C:\ProgramData\SistemaCursos` para uma mídia externa.
3. No computador de destino, instale o SistemaCursos com o mesmo instalador.
4. Se o sistema abrir ao final, feche-o com **Ctrl+C**.
5. Copie a pasta `SistemaCursos` transferida para
   `C:\ProgramData\SistemaCursos` no computador de destino. Se já houver dados no
   destino, faça backup e preserve-os antes de substituir.
6. Abra o sistema e confira os dados e os backups.
7. Gere um backup manual no computador de destino.

Não apague os dados do computador de origem antes de confirmar que a transferência
funcionou no destino.

## 8. Remover dados permanentemente

A remoção de dados é separada da desinstalação e não pode ser desfeita:

1. Copie para mídia externa os backups que deseja guardar.
2. Feche o servidor com **Ctrl+C**.
3. Use o atalho **Remover dados permanentemente** no menu Iniciar.
4. Digite exatamente `APAGAR` para confirmar.
5. Aguarde a mensagem de dados removidos.

Essa ação apaga `C:\ProgramData\SistemaCursos`, incluindo banco, backups,
históricos, logs, configurações e chave de sessão local.

## 9. Limitações e recomendações

- A restauração substitui o banco inteiro; não existe restauração parcial por
  tabela.
- O agendador automático depende do servidor estar em execução; a recuperação
  cobre a próxima inicialização.
- Guarde cópias dos backups em mídia externa e em local diferente do computador.
- Nunca envie o banco inteiro, `secret.key` ou dados pessoais sem necessidade.
