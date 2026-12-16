# Manual de operação — Sistema de Gestão de Cursos

Este manual é para quem vai instalar e usar o Sistema de Gestão de Cursos no dia
a dia. Não é necessário saber programar.

## 1. O que é necessário

- Um computador Windows x64. A referência validada é Windows 11 x64; o Windows
  10 não foi validado separadamente.
- O SistemaCursos instalado nesse computador.
- Um navegador atualizado (Microsoft Edge, Google Chrome ou Mozilla Firefox).
- Uma pasta ou mídia externa (pen drive ou HD externo) para guardar cópias dos
  backups.
- Permissão de administrador apenas para instalar ou desinstalar o programa.

O sistema é individual, funciona offline e é acessado somente nesse computador.
Não é necessário configurar rede, IP, firewall, internet ou outros computadores.
Não é necessário instalar Python, banco de dados, servidor ou qualquer
ferramenta de desenvolvimento.

## 2. Instalar ou reinstalar

1. Dê dois cliques no instalador `SistemaCursos-Setup-0.1.0.exe`.
2. Quando o Windows solicitar, autorize a execução como administrador.
3. Clique em **Avançar** e mantenha a pasta sugerida
   `C:\Program Files\SistemaCursos`.
4. Na página de opções adicionais, marque **Criar atalho na área de trabalho**
   somente se desejar esse atalho.
5. Clique em **Instalar** e aguarde a conclusão.
6. Na tela final, clique em **Concluir**. Se desejar, marque
   **Abrir o SistemaCursos agora** antes de concluir.
7. No menu Iniciar, procure a pasta **Sistema de Gestão de Cursos**.

O instalador cria:

- **Abrir SistemaCursos** — inicia o sistema e abre o navegador;
- **Verificar servidor** — mostra se o servidor local está ativo;
- **Manual de operação** — abre este manual;
- **Remover dados permanentemente** — apaga banco, backups, logs e configurações;
- **Desinstalar Sistema de Gestão de Cursos** — remove somente o programa.

Reinstalar ou atualizar usando o mesmo instalador preserva os dados existentes
em `C:\ProgramData\SistemaCursos`. Feche o sistema com **Ctrl+C** antes de
instalar uma nova versão.

## 3. Primeiro acesso

1. Use o atalho **Abrir SistemaCursos** no menu Iniciar.
2. Uma janela de controle mostrará o endereço `http://127.0.0.1:8000`.
3. O navegador padrão abre automaticamente quando o servidor estiver pronto.
4. O sistema abre diretamente no painel, sem login.

Não há login, senha, token de configuração ou cadastro de usuário.

Se o navegador não abrir automaticamente, abra o Edge, Chrome ou Firefox e digite
`http://127.0.0.1:8000`. O endereço funciona somente neste computador.

## 4. Cadastrar os primeiros dados

A ordem abaixo ajuda a começar sem deixar cadastros incompletos:

1. **Responsáveis**: cadastre o responsável financeiro do aluno (nome,
   documento e contato). Se o próprio aluno for responsável financeiro, ele
   também pode ser vinculado como responsável.
2. **Professores**: cadastre os professores com nome e contato.
3. **Cursos**: cadastre o curso com nome, carga horária, duração e valor padrão
   da mensalidade, quando houver.
4. **Turmas**: cadastre a turma vinculada a um curso e a um professor, com dias
   da semana, horários, período e capacidade de vagas.
5. **Alunos**: cadastre o aluno e vincule o responsável financeiro.
6. **Matrículas**: matricule o aluno em um curso e em uma turma, informe data de
   início, valor contratado e dia de vencimento.
7. **Financeiro**: gere as mensalidades por competência e registre os
   pagamentos. Os recibos podem ser emitidos em PDF.
8. **Frequência**: crie as aulas da turma e registre presenças, faltas e faltas
   justificadas.
9. **Relatórios**: consulte e exporte os relatórios administrativos,
   financeiros e acadêmicos em PDF e Excel.

Use o menu lateral para navegar entre os módulos. Os campos obrigatórios são
indicados nas telas. Faça um backup manual depois de cadastrar os primeiros
dados.

## 5. Iniciar e encerrar o sistema

- Para iniciar, use o atalho **Abrir SistemaCursos**.
- A janela de controle precisa permanecer aberta enquanto o sistema estiver em
  uso. Ela pode ser minimizada.
- Para encerrar com segurança, pressione **Ctrl+C** na janela de controle e
  aguarde a mensagem de encerramento.
- Não feche a janela à força durante backup ou restauração.
- Se aparecer “O SistemaCursos já está em execução”, ele já está ativo; o
  navegador deve abrir automaticamente. Não é necessário iniciar outra cópia.
- Para abrir manualmente, acesse `http://127.0.0.1:8000` no navegador.

## 6. Onde ficam os dados

| Item | Local |
|---|---|
| Programa | `C:\Program Files\SistemaCursos` |
| Dados, banco e backups | `C:\ProgramData\SistemaCursos` |
| Banco de dados | `C:\ProgramData\SistemaCursos\sistema.db` |
| Backups automáticos | `C:\ProgramData\SistemaCursos\backups\automaticos` |
| Backups manuais e de segurança | `C:\ProgramData\SistemaCursos\backups\manuais` |
| Logs técnicos | `C:\ProgramData\SistemaCursos\logs\app.log` |

O banco de dados **nunca** fica em `Program Files`. A pasta de dados e os backups
não são apagados ao atualizar, reinstalar ou desinstalar normalmente. Não edite,
mova ou apague arquivos dessa pasta com o sistema em execução.

## 7. Backup automático e manual

O sistema cria um backup automático todos os dias às 23h (horário de Brasília).
Se o computador estiver desligado nesse horário, ele tenta recuperar a execução
na próxima vez que o sistema for iniciado. Os backups automáticos com mais de
30 dias são removidos automaticamente; os backups manuais e de segurança são
preservados.

Para gerar um backup manual:

1. Abra **Backup** no menu lateral.
2. Escreva uma descrição, por exemplo “Antes de atualizar”.
3. Clique em **Gerar backup manual**.
4. Aguarde a mensagem de sucesso.
5. O arquivo ficará em `C:\ProgramData\SistemaCursos\backups\manuais`.

Faça um backup manual antes de atualizar, reinstalar ou fazer uma alteração
importante.

## 8. Verificar um backup

1. Abra **Backup**.
2. Localize o backup na lista.
3. Clique em **Verificar**.
4. O sistema confere o arquivo, o código SHA-256 e a integridade do banco.
5. O resultado aparece na tela e nas operações recentes.

Verifique o backup antes de restaurar e antes de atualizar o sistema.

## 9. Restaurar um backup

**Atenção:** restaurar substitui os dados atuais pelos dados do backup escolhido.
Se precisar guardar o estado atual, gere um backup manual antes.

1. Abra **Backup**.
2. Localize o backup desejado e clique em **Restaurar**.
3. Confira data, tipo e situação do backup.
4. Digite exatamente `RESTAURAR`.
5. Clique em **Restaurar dados**.
6. Aguarde. O sistema entra em manutenção, cria um backup de segurança do estado
   atual e valida o banco restaurado.
7. Se algo falhar, o sistema tenta devolver o banco anterior automaticamente.

Não desligue o computador nem feche a janela de controle durante a restauração.

## 10. Copiar backups para fora do computador

1. Abra a pasta `C:\ProgramData\SistemaCursos\backups`.
2. Copie as pastas `automaticos` e `manuais` para um pen drive, HD externo ou
   pasta de backup da instituição.
3. Faça isso regularmente e guarde uma cópia em local diferente do computador.
4. Para restaurar em outro computador, consulte a seção 11.

O sistema não envia backups para internet, nuvem ou e-mail.

## 11. Transferir os dados para outro computador

Para levar o sistema completo (banco, backups, configurações e histórico) para
outro computador Windows:

1. No computador atual, feche o SistemaCursos com **Ctrl+C** e aguarde o
   encerramento completo.
2. Copie a pasta inteira `C:\ProgramData\SistemaCursos` para um pen drive, HD
   externo ou pasta de backup. Não copie apenas o arquivo `sistema.db` enquanto o
   sistema estiver aberto.
3. No computador de destino, instale o SistemaCursos com o mesmo instalador e
   conclua a instalação.
4. Se o sistema abrir automaticamente ao final, feche-o com **Ctrl+C**.
5. Copie a pasta `SistemaCursos` transferida para
   `C:\ProgramData\SistemaCursos` no computador de destino. Se já existir uma
   pasta de dados no destino, preserve-a antes substituindo somente quando tiver
   certeza.
6. Abra o sistema pelo atalho **Abrir SistemaCursos** e confira painel,
   cadastros, financeiro, frequência, relatórios e backups.
7. Faça um novo backup manual no computador de destino.

Os dados antigos não devem ser apagados do computador de origem até que a
transferência tenha sido conferida no destino.

## 12. Atualizar ou reinstalar o sistema

1. Faça um backup manual.
2. Feche o servidor com **Ctrl+C** na janela de controle.
3. Execute o instalador novo ou o mesmo instalador como administrador.
4. Mantenha a pasta sugerida e conclua a instalação.
5. O instalador substitui somente os arquivos do programa em `Program Files`.
6. Banco, backups, logs e configurações em `ProgramData` são preservados.
7. Abra o sistema pelo atalho **Abrir SistemaCursos** e confira os dados.

## 13. Se o sistema não abrir

Verifique, nesta ordem:

1. A janela de controle do servidor está aberta?
2. O endereço digitado é `http://127.0.0.1:8000`?
3. Feche e abra novamente pelo atalho **Abrir SistemaCursos**.
4. Use o atalho **Verificar servidor** no menu Iniciar.
5. Consulte `C:\ProgramData\SistemaCursos\logs\app.log`.
6. Se uma caixa de mensagem aparecer, leia a orientação exibida e confira o log
   antes de tentar novamente.

Como o acesso é somente local, problemas de rede, Wi-Fi, IP ou firewall não se
aplicam a este sistema. Para situações mais detalhadas, consulte o
[guia de Recuperação](RECUPERACAO.md) (também disponível como `Recuperacao.pdf`
no pacote de instalação).

## 14. Desinstalar sem perder dados

1. Feche o servidor na janela de controle com **Ctrl+C**.
2. Abra **Configurações > Aplicativos** no Windows ou use o atalho
   **Desinstalar Sistema de Gestão de Cursos** no menu Iniciar.
3. Conclua a desinstalação.
4. A desinstalação remove somente o programa, os atalhos e o registro de
   desinstalação.
5. Banco, backups, logs e configurações permanecem em
   `C:\ProgramData\SistemaCursos`.
6. Se desejar usar o sistema novamente depois, execute o instalador; os dados
   anteriores serão reconhecidos.

## 15. Remover os dados permanentemente

A remoção de dados é uma ação separada da desinstalação normal e **não pode ser
desfeita**.

1. Faça uma cópia dos backups em mídia externa, se precisar guardá-los.
2. Feche o servidor com **Ctrl+C**.
3. Use o atalho **Remover dados permanentemente** no menu Iniciar.
4. Digite exatamente `APAGAR` e pressione Enter para confirmar.
5. Aguarde a mensagem de dados removidos.

Essa ação apaga o banco de dados, backups automáticos e manuais, histórico,
logs, configurações e chave de sessão. Não use se houver qualquer dúvida.

## 16. Recomendações de segurança

- Mantenha o Windows e o antivírus atualizados.
- Guarde backups em local separado do computador.
- Não abra, edite ou compartilhe o arquivo `secret.key`, que protege apenas a
  sessão local e o CSRF.
- Não publique dados pessoais de alunos, responsáveis ou pagamentos.
- Confirme a identidade do responsável antes de restaurar um backup.
- Use o sistema somente no computador onde ele foi instalado.
- Não exponha o endereço em redes locais nem altere o servidor para escutar fora
  de `127.0.0.1`.

## 17. Suporte técnico

Ao pedir ajuda, informe:

- o que estava tentando fazer;
- a mensagem exibida;
- o horário aproximado;
- as últimas linhas de `C:\ProgramData\SistemaCursos\logs\app.log`;
- a versão do Windows e a versão do SistemaCursos.

Nunca envie o arquivo `secret.key`, dados pessoais desnecessários ou backups
completos sem orientação.
