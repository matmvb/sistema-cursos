# Recuperação e diagnóstico — Sistema de Gestão de Cursos

Este guia é para situações em que o sistema não inicia, o navegador não abre ou
os dados precisam ser preservados antes de uma intervenção. Ele não substitui o
manual de operação nem o guia de backup.

**Regra principal:** em caso de dúvida, não apague o banco, não apague os
backups e não execute reparos manuais. Preserve os arquivos e procure suporte.
Este guia complementa o [Manual de operação](MANUAL-OPERACAO.md) e o
[guia de Backup e Restauração](GUIA-BACKUP-RESTAURACAO.md), também disponíveis
como PDFs no pacote de instalação.

## 1. Onde ficam os arquivos

| Item | Local |
|---|---|
| Programa | `C:\Program Files\SistemaCursos` |
| Dados | `%PROGRAMDATA%\SistemaCursos` |
| Banco | `%PROGRAMDATA%\SistemaCursos\sistema.db` |
| Backups automáticos | `%PROGRAMDATA%\SistemaCursos\backups\automaticos` |
| Backups manuais | `%PROGRAMDATA%\SistemaCursos\backups\manuais` |
| Histórico de backups | `%PROGRAMDATA%\SistemaCursos\backups\history.jsonl` |
| Eventos de backup | `%PROGRAMDATA%\SistemaCursos\backups\events.jsonl` |
| Logs | `%PROGRAMDATA%\SistemaCursos\logs\app.log` |
| Controle de instância | `%PROGRAMDATA%\SistemaCursos\server.lock` |
| Chave de sessão | `%PROGRAMDATA%\SistemaCursos\secret.key` |

O `secret.key` protege apenas a sessão local e o CSRF. Ele não é a senha do
sistema e não deve ser publicado.

## 2. Aplicativo não inicia

Siga a ordem abaixo:

1. Verifique se o sistema já está em execução. Se estiver, o atalho deve abrir o
   navegador em vez de iniciar outra instância.
   Se uma caixa de mensagem de erro aparecer, leia a orientação exibida; os
   detalhes técnicos ficam no log.
2. Confirme se a porta 8000 está livre.
3. Consulte o log em `%PROGRAMDATA%\SistemaCursos\logs\app.log`.
4. Verifique se há espaço livre em disco.
5. Verifique se o usuário consegue gravar em `%PROGRAMDATA%\SistemaCursos`.
6. Tente iniciar novamente pelo atalho **Abrir SistemaCursos**.
7. Se a janela fechar rapidamente, execute o atalho **Verificar servidor** no
   menu Iniciar. Ele mantém a janela aberta e mostra o resultado.

Não há necessidade de executar o aplicativo permanentemente como
administrador. A elevação é usada apenas para instalar ou desinstalar.

### Se a mensagem indicar porta ocupada

Siga a seção 4.

### Se a mensagem indicar erro de banco de dados

Siga a seção 5.

### Se não houver mensagem visível

Anote o horário e consulte o final do arquivo de log. Se o log não existir,
verifique se `%PROGRAMDATA%\SistemaCursos` foi criado e se o usuário tem
permissão de escrita.

## 3. Navegador não abre

1. Confirme se a janela de controle do servidor está aberta.
2. Use o atalho **Verificar servidor**.
3. Se o servidor estiver ativo, abra manualmente:

```text
http://127.0.0.1:8000
```

4. Se o endereço abrir em outro navegador, o problema é do navegador padrão.
5. Se a página não abrir em nenhum navegador, o problema é do servidor ou da
   porta 8000, não do navegador.

Não altere o endereço para `0.0.0.0` nem tente acessar pelo IP da máquina. O
sistema foi projetado para responder somente em `127.0.0.1`.

## 4. Porta 8000 ocupada

A porta 8000 é usada pelo servidor local. Se outro programa estiver usando essa
porta, o SistemaCursos não consegue iniciar.

Para identificar o processo no Windows:

```powershell
Get-NetTCPConnection -LocalPort 8000 -State Listen
```

ou:

```bat
netstat -ano | findstr :8000
```

Anote o PID exibido e consulte o nome do processo:

```bat
tasklist /FI "PID eq NUMERO_DO_PID"
```

Troque `NUMERO_DO_PID` pelo número encontrado.

- Feche o programa responsável **somente se você souber o que ele é**.
- Não encerre processos do Windows ou processos desconhecidos.
- Não altere o bind do SistemaCursos para `0.0.0.0`.
- Não crie regra de firewall.
- Se não souber identificar o processo, reinicie o computador e tente novamente.
- Se o problema persistir, procure suporte informando o PID e o nome do processo.

## 5. Banco de dados possivelmente corrompido

Sinais possíveis:

- erro de SQLite ao abrir;
- erro de integridade;
- o sistema inicia e não consegue carregar dados;
- mensagem repetida no log.

Procedimento seguro:

1. **Pare de usar o sistema.**
2. Não apague `sistema.db`, `sistema.db-wal` ou `sistema.db-shm`.
3. Não execute ferramentas de reparo manual.
4. Faça uma cópia da pasta abaixo para um local externo seguro:

```text
%PROGRAMDATA%\SistemaCursos
```

5. Preserve também os backups.
6. Se o sistema ainda abrir, use a tela **Backup** para verificar um backup e
   restaurar um arquivo validado.
7. Se o sistema não abrir, não substitua o banco manualmente sem orientação
   técnica.
8. Procure suporte com o log e a informação de quando o problema começou.

A restauração pela interface cria um backup de segurança antes de substituir o
banco. Ela é o procedimento recomendado quando o sistema está funcional.

## 6. Restauração de backup

1. Abra **Backup**.
2. Confira se o arquivo escolhido está com situação **Válido**.
3. Verifique a integridade e o SHA-256 pela interface.
4. Entenda que a restauração **substitui o estado atual dos dados** pelo backup.
5. Se possível, gere também um backup manual do estado atual antes de restaurar.
6. Digite exatamente `RESTAURAR`.
7. Não desligue o computador durante a operação.
8. Aguarde a conclusão.
9. Confira dashboard, cadastros, matrículas, financeiro, frequência e
   relatórios.
10. Se a restauração falhar, o sistema tenta recuperar o banco anterior. Consulte
    o log e procure suporte.

Não interrompa a restauração fechando a janela à força.

## 7. Problemas de permissão

A pasta de dados é:

```text
%PROGRAMDATA%\SistemaCursos
```

- A instalação pode exigir administrador.
- O uso normal deve ser feito com o usuário comum, sem “Executar como
  administrador”.
- Não conceda controle total indiscriminadamente para todos os usuários.
- Não desative o antivírus nem crie exclusões sem orientação.
- Se houver erro de gravação, verifique espaço em disco, permissões da pasta e
  políticas de segurança da máquina.
- Preserve os arquivos antes de qualquer alteração de permissão.

## 8. Aplicativo fecha inesperadamente

1. Verifique se havia backup, restauração ou outra operação em andamento.
2. Aguarde alguns instantes antes de reabrir.
3. Consulte o log em `%PROGRAMDATA%\SistemaCursos\logs\app.log`.
4. Preserve o banco e os backups; não apague arquivos SQLite.
5. Abra novamente pelo atalho **Abrir SistemaCursos**.
6. Se o fechamento se repetir, pare de tentar e procure suporte com o log.

Se o computador tiver sido desligado de forma abrupta, o SQLite normalmente
recupera o banco na próxima abertura, mas a verificação de integridade e um
backup validado devem ser conferidos.

## 9. Reinstalação e recuperação dos dados

- A pasta `C:\Program Files\SistemaCursos` contém o programa.
- A pasta `%PROGRAMDATA%\SistemaCursos` contém os dados.
- A desinstalação normal remove o programa e **preserva** os dados.
- Para reinstalar sem perder dados:
  1. Feche o servidor com **Ctrl+C**.
  2. Execute o instalador `SistemaCursos-Setup-0.1.0.exe` como administrador.
  3. Mantenha a pasta padrão `C:\Program Files\SistemaCursos`.
  4. Conclua a instalação e abra pelo atalho **Abrir SistemaCursos**.
  5. Confira se os dados anteriores aparecem no painel e nos cadastros.
- A reinstalação usa o mesmo banco existente, se ele estiver preservado.
- A remoção permanente dos dados é uma ação separada e exige confirmação
  digitada (`APAGAR`).

Antes de desinstalar, faça uma cópia dos backups. Não use o atalho **Remover
dados permanentemente** se houver qualquer dúvida sobre a necessidade dos dados.
Para transferir os dados para outro computador, consulte a
[seção 11 do Manual de operação](MANUAL-OPERACAO.md#11-transferir-os-dados-para-outro-computador).

## 10. Quando solicitar suporte

Informe:

- a mensagem de erro exibida;
- o horário aproximado;
- a operação que estava sendo realizada;
- a versão instalada do SistemaCursos;
- a versão do Windows;
- as últimas linhas do log `%PROGRAMDATA%\SistemaCursos\logs\app.log`;
- o resultado do atalho **Verificar servidor**.

Não envie:

- o banco `sistema.db`;
- backups completos;
- o arquivo `secret.key`;
- dados pessoais de alunos, responsáveis ou pagamentos sem necessidade.

Se for necessário enviar um trecho de log, revise-o antes para remover dados
pessoais.
