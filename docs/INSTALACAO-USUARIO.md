# Guia de instalação — Sistema de Gestão de Cursos

Este guia explica como instalar, abrir, reinstalar e desinstalar o Sistema de
Gestão de Cursos em um computador Windows. Não é necessário instalar Python,
banco de dados ou qualquer ferramenta de desenvolvimento.

## 1. O que você precisa

- Computador Windows x64. A referência validada é Windows 11 x64; o Windows 10
  não foi validado separadamente.
- Permissão de administrador para instalar ou desinstalar.
- Navegador atualizado: Microsoft Edge, Google Chrome ou Mozilla Firefox.
- Espaço livre em disco para o programa e para os dados.
- O pacote de instalação fornecido:
  - `SistemaCursos-Setup-0.1.0.exe`
  - `SHA256SUMS.txt`
  - `LEIA-ME.txt`
  - pasta `Documentacao`.

Não é necessária conexão com internet para instalar nem para usar o sistema.

## 2. Conferir o arquivo de instalação

O instalador deve se chamar `SistemaCursos-Setup-0.1.0.exe` e ter exatamente
32.214.915 bytes.

Se precisar conferir a integridade pelo PowerShell, execute na pasta do pacote:

```powershell
Get-FileHash .\SistemaCursos-Setup-0.1.0.exe -Algorithm SHA256
```

O resultado esperado começa por:

```text
05EACF0A4AF062FD06B4319CBD3A4CD3714C8C003880E202A1710D7BAC7029EE
```

Confira também o arquivo `SHA256SUMS.txt` que acompanha o pacote.

## 3. Instalar

1. Dê dois cliques em `SistemaCursos-Setup-0.1.0.exe`.
2. Quando o Windows perguntar se deseja permitir a execução, clique em **Sim**
   para executar como administrador.
3. Na tela de boas-vindas, clique em **Avançar**.
4. Na pasta de instalação, mantenha a sugerida:
   `C:\Program Files\SistemaCursos`.
5. Na página de opções adicionais, marque **Criar atalho na área de trabalho**
   somente se quiser esse atalho adicional.
6. Clique em **Instalar** e aguarde a cópia dos arquivos.
7. Na tela final, clique em **Concluir**. Se quiser abrir o sistema agora,
   marque **Abrir o SistemaCursos agora** antes de concluir.

O instalador cria os atalhos no menu Iniciar na pasta **Sistema de Gestão de
Cursos**:

- **Abrir SistemaCursos**;
- **Verificar servidor**;
- **Manual de operação**;
- **Remover dados permanentemente**;
- **Desinstalar Sistema de Gestão de Cursos**.

Também são criados `C:\ProgramData\SistemaCursos` e suas subpastas de dados,
backups, logs e arquivos temporários. O instalador não abre portas de rede nem
cria regras de firewall.

## 4. Abrir e começar a usar

1. Abra o menu Iniciar e clique em **Sistema de Gestão de Cursos**.
2. Clique em **Abrir SistemaCursos**.
3. Uma janela de controle exibirá `http://127.0.0.1:8000`. Mantenha-a aberta ou
   minimizada enquanto estiver usando o sistema.
4. O navegador padrão abre automaticamente quando o servidor estiver pronto.
5. O painel abre sem login, senha ou token.

Se o navegador não abrir sozinho, digite `http://127.0.0.1:8000` no Edge, Chrome
ou Firefox. O endereço funciona apenas neste computador.

Para encerrar com segurança, clique na janela de controle e pressione **Ctrl+C**.
Aguarde a mensagem de encerramento antes de desligar o computador.

## 5. Onde ficam os dados

- Programa: `C:\Program Files\SistemaCursos`.
- Banco, backups, logs e configurações: `C:\ProgramData\SistemaCursos`.
- Banco de dados: `C:\ProgramData\SistemaCursos\sistema.db`.
- Backups manuais: `C:\ProgramData\SistemaCursos\backups\manuais`.

O banco de dados é criado automaticamente na primeira execução, com as
migrações necessárias aplicadas pelo próprio sistema. O instalador não apaga
dados existentes e a desinstalação normal também os preserva.

## 6. Reinstalar ou atualizar

1. Feche o servidor com **Ctrl+C**.
2. Faça um backup manual pelo menu **Backup**, se possível.
3. Execute o instalador novamente como administrador e mantenha a pasta padrão.
4. Conclua a instalação e abra o sistema pelo atalho **Abrir SistemaCursos**.
5. Confira os dados e gere um novo backup.

Os dados em `C:\ProgramData\SistemaCursos` são preservados.

## 7. Desinstalar

### Desinstalar mantendo os dados

1. Feche o servidor com **Ctrl+C**.
2. Abra **Configurações > Aplicativos** no Windows ou use o atalho
   **Desinstalar Sistema de Gestão de Cursos**.
3. Siga as instruções da tela e aguarde a remoção.
4. O programa, os atalhos e o registro de desinstalação serão removidos.
5. O banco, os backups, os logs e as configurações continuarão em
   `C:\ProgramData\SistemaCursos`.

Para voltar a usar o sistema depois, execute o instalador novamente: os dados
anteriores serão reconhecidos.

### Remover também os dados

A remoção dos dados é uma ação separada e irreversível. Use somente quando tiver
certeza:

1. Faça uma cópia externa dos backups que deseja guardar.
2. Feche o servidor com **Ctrl+C**.
3. Abra o atalho **Remover dados permanentemente** no menu Iniciar.
4. Digite exatamente `APAGAR` e pressione Enter.
5. Aguarde a confirmação de remoção.

Essa ação apaga o banco de dados, backups, históricos, logs, configurações e a
chave de sessão local. Consulte o [Manual de operação](MANUAL-OPERACAO.md) e o
[guia de Backup e Restauração](GUIA-BACKUP-RESTAURACAO.md) para os procedimentos
completos.

## 8. Se algo não abrir

1. Confirme que a janela de controle do servidor está aberta.
2. Confirme o endereço `http://127.0.0.1:8000`.
3. Use o atalho **Verificar servidor** no menu Iniciar.
4. Consulte o [guia de Recuperação](RECUPERACAO.md) (também disponível como
   `Recuperacao.pdf` no pacote de instalação).
5. Se precisar de suporte, informe a mensagem exibida, o horário aproximado e as
   últimas linhas de `C:\ProgramData\SistemaCursos\logs\app.log`. Nunca envie o
   arquivo `secret.key` nem dados pessoais desnecessários.
