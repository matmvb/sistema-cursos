# Implantação Windows — referência técnica

> **Estado deste documento:** a versão 0.1.0 foi concluída e instalada com
> sucesso em ambiente Windows de destino. O instalador Windows utiliza **NSIS
> 3.13**, com compactação Zlib e sem plugins de terceiros. Executáveis,
> instaladores, pacotes de entrega e evidências locais de build/homologação não
> são versionados neste repositório.
>
> Para gerar os artefatos, consulte [`BUILD-WINDOWS.md`](BUILD-WINDOWS.md). Para
> instalar e usar o programa, consulte [`INSTALACAO-USUARIO.md`](INSTALACAO-USUARIO.md)
> e [`MANUAL-OPERACAO.md`](MANUAL-OPERACAO.md).

### Artefatos gerados localmente

| Artefato (não versionado) | Situação |
|---|---|
| `dist/SistemaCursos/SistemaCursos.exe` | Executável Windows gerado pelo build PyInstaller |
| `dist/installer/SistemaCursos-Setup-0.1.0.exe` | Instalador NSIS 3.13 com o executável e documentos de suporte |
| `dist/entrega/SistemaCursos-Entrega-0.1.0/` | Pacote local de transferência com instalador, hashes, manifesto, LEIA-ME e PDFs |

Os diretórios `dist/`, `data/`, `backups/`, `.venv*` e artefatos de build são
ignorados pelo Git. O pacote gerado não contém banco, backups, logs,
`secret.key`, `.env` ou dados de teste. A máquina de destino não precisa de
Python, pip, ambiente virtual, código-fonte ou internet.

## 1. Requisitos

### Computador de uso

- Windows x64. Referência validada: Windows 11 x64. Windows 10 ainda não foi
  validado.
- 4 GB de RAM (recomendado 8 GB).
- 2 GB livres em `C:\Program Files` e espaço para dados/backups em
  `C:\ProgramData`.
- Porta TCP 8000 livre **apenas em loopback**.
- Nenhuma conexão com internet é necessária em runtime.
- Não é necessário configurar rede, IP fixo, firewall ou segundo computador.

### Build

- Windows x64 (referência: Windows 11 x64; Windows 10 pendente).
- Python **3.12.x x64**.
- PyInstaller **6.11.1**.
- **NSIS 3.13** (`makensis.exe`, origem oficial
  `https://nsis.sourceforge.io/Download` / SourceForge `nsis-3.13.zip`).
  - Licença compatível com uso comercial: núcleo e plugins distribuídos sob
    zlib/libpng; o componente LZMA (CPL 1.0) **não é utilizado**.
  - Compactação: **Zlib** (`SetCompressor zlib`).
  - Plugins utilizados: somente os padrões do NSIS `nsExec` e `nsDialogs`.
  - Acesso opcional ao compilador: `NSIS_HOME` ou `-NsisHome` no `build.ps1`,
    PATH (`makensis.exe`) ou diretórios padrão de instalação.
- Acesso ao código-fonte e às dependências de `requirements-build.txt`.

## 2. Estrutura final

```text
C:\Program Files\SistemaCursos\
├── SistemaCursos.exe
├── _internal\... (bibliotecas, templates, static, migrações, tzdata)
├── docs\
├── scripts\
│   ├── diagnostico-instalado.bat
│   └── remover-dados.bat
└── Uninstall.exe

C:\ProgramData\SistemaCursos\
├── sistema.db
├── backups\
│   ├── automaticos\
│   ├── manuais\
│   ├── history.jsonl
│   └── events.jsonl
├── logs\
├── temp\
├── secret.key
└── config.json (reservado)
```

- `Program Files` contém somente a aplicação.
- `ProgramData` contém dados permanentes e **nunca** é apagado por atualização.
- O banco nunca fica em `Program Files`.
- A chave `secret.key` existente nunca é recriada.
- Backups nunca são apagados pela instalação, atualização ou desinstalação.
- A pasta de dados e suas subpastas recebem permissão de modificação para
  `Usuários` (`*S-1-5-32-545`), permitindo uso sem elevação.

## 3. Build do executável e do instalador

O build Windows é executado em Windows x64 com Python 3.12 x64, PyInstaller e
NSIS 3.13. Os comandos completos, validações e detalhes do script estão em
[`BUILD-WINDOWS.md`](BUILD-WINDOWS.md).

```powershell
.\build\windows\build.ps1
```

Saídas geradas localmente (não versionadas):

```text
dist\SistemaCursos\SistemaCursos.exe
dist\SistemaCursos\_internal\...
dist\installer\SistemaCursos-Setup-0.1.0.exe
```

O `.spec` empacota templates, arquivos estáticos, migrações Alembic, tzdata,
ReportLab, openpyxl, Uvicorn e Alembic em modo `onedir`, sem banco, backups,
logs, `secret.key` ou dados de teste. Para gerar somente o executável, use
`.\build\windows\build.ps1 -SkipInstaller`.

## 4. Instalador Windows

O instalador é definido em `installer\sistema-cursos.nsi` e utiliza NSIS 3.13
com compactação Zlib, sem LZMA e sem plugins de terceiros. Requer Windows x64 e
elevação administrativa; instala em `C:\Program Files\SistemaCursos` por
padrão, cria os atalhos e as pastas de dados em
`C:\ProgramData\SistemaCursos`, verifica se o servidor está em execução sem
encerrar processos, não cria regras de firewall e preserva os dados na
desinstalação normal. O script inclui os documentos de suporte presentes em
`docs\`. Detalhes e validação em [`BUILD-WINDOWS.md`](BUILD-WINDOWS.md).

## 5. Instalação

1. Execute `SistemaCursos-Setup-0.1.0.exe` como administrador.
2. Aceite o diretório padrão `C:\Program Files\SistemaCursos`.
3. Escolha as opções adicionais (atalho na área de trabalho é opcional).
4. Conclua a instalação.
5. Abra “Abrir SistemaCursos” no menu iniciar.
6. A janela exibirá somente `http://127.0.0.1:8000`.
7. O navegador padrão abre automaticamente quando o servidor estiver pronto.

O sistema abre diretamente no painel. Não há tela de login, senha, token de
configuração ou cadastro de usuário.

## 6. Firewall e rede

Este projeto **não altera o firewall do Windows** e não abre portas externas.
A aplicação escuta apenas em `127.0.0.1`, portanto não há acesso por outros
computadores, nem por Wi-Fi, LAN, VPN ou internet.

- Não é necessário liberar a porta 8000.
- Não configure port forwarding no roteador.
- Não exponha o serviço em `0.0.0.0`.
- Não há página ou script de configuração de rede.

## 7. Inicialização e encerramento

O `SistemaCursos.exe` é o launcher:

| Comando | Função |
|---|---|
| `SistemaCursos.exe` | inicia o servidor e abre o navegador |
| `SistemaCursos.exe --no-browser` | inicia o servidor sem abrir o navegador |
| `SistemaCursos.exe --check` | verifica se está ativo |
| `SistemaCursos.exe --urls` | mostra o endereço local |
| `SistemaCursos.exe --open` | abre o navegador se o servidor estiver ativo |
| `SistemaCursos.exe --version` | mostra a versão |

- Apenas um worker Uvicorn é utilizado, em `127.0.0.1`.
- A janela de controle do servidor permanece aberta. Ela exibe o endereço e
  mensagens amigáveis, e permite encerrar com **Ctrl+C**; pode ser minimizada.
- Em erro de inicialização no Windows, o launcher também prevê uma caixa de
  mensagem amigável, mantendo os detalhes técnicos em
  `C:\ProgramData\SistemaCursos\logs\app.log`.
- Se o sistema já estiver em execução, o launcher abre o navegador em vez de
  iniciar uma segunda instância.
- A porta 8000 ocupada por outro programa não provoca troca automática de porta
  nem encerramento do processo conflitante.
- O launcher mantém um lock de sistema (`server.lock`) na pasta de dados; não é
  apenas um PID em arquivo. O sistema operacional libera o lock automaticamente
  se o processo terminar. Isso impede duas instâncias usando o mesmo banco.
- Se a porta estiver ocupada pelo próprio sistema, o launcher informa que já está
  ativo.
- Se estiver ocupada por outro programa, informa o conflito.
- Encerre com **Ctrl+C** na janela do servidor. O encerramento é gracioso:
  aguarda conexões, para o agendador, fecha o engine e descarrega o WAL.
- Evite fechar a janela abruptamente durante backup ou restauração.
- Não há serviço Windows nesta versão; a inicialização automática com o Windows
  não foi validada e não é instalada por padrão.

## 8. Backup e restauração

- Backup automático diário às 23:00 `America/Sao_Paulo`, com recuperação na
  próxima inicialização e retenção de 30 dias.
- Backup manual em `/backup`.
- Verificação recalcula SHA-256 e integridade SQLite.
- Restauração exige digitar `RESTAURAR`, cria backup de segurança, entra em
  manutenção, substitui o banco e valida; falhas tentam rollback.
- Os arquivos ficam em `C:\ProgramData\SistemaCursos\backups`.
- Copie periodicamente os backups para mídia externa; a aplicação não replica
  para nuvem ou unidade externa.
- Em caso de falha, consulte `docs/RECUPERACAO.md`.

## 9. Atualização

1. Faça um backup manual.
2. Feche o servidor na janela (Ctrl+C).
3. Execute o novo instalador sobre a instalação atual.
4. O instalador substitui somente `Program Files`.
5. `ProgramData` (banco, backups, logs, chave e configurações) é preservado.
6. Abra o servidor.
7. O Alembic aplica migrações na inicialização.
8. Confirme `/healthz` e a revisão do schema.
9. Verifique dados e backups.

O instalador verifica se `SistemaCursos.exe` está em execução e solicita o
fechamento antes de continuar.

## 10. Desinstalação

- A desinstalação remove somente `C:\Program Files\SistemaCursos` (ou o
  diretório escolhido na instalação), atalhos e registro de desinstalação.
- Banco, backups, logs, histórico, chave e configurações permanecem em
  `ProgramData`.
- Para remover os dados, use “Remover dados permanentemente” no menu iniciar ou
  `scripts\remover-dados.bat`.
- O script exige digitar `APAGAR` e avisa que a ação não pode ser desfeita.
- Uma cópia externa dos backups deve ser feita antes.
- Procedimentos de falha e preservação de dados estão em `docs/RECUPERACAO.md`.

## 11. Teste de instalação limpa (obrigatório em Windows)

Checklist detalhado em `docs/CHECKLIST-IMPLANTACAO.md` e roteiro
`docs/HOMOLOGACAO-COMPUTADOR-B.md`. Resumo:

1. Máquina limpa Windows x64 compatível (referência Windows 11 x64; Windows 10
   ainda não validado).
2. Instalar o sistema.
3. Confirmar diretórios.
4. Abrir o painel diretamente, sem login.
5. Inserir dados fictícios.
6. Reiniciar o computador.
7. Confirmar persistência.
8. Confirmar que a porta 8000 não responde em outros computadores.
9. Gerar PDF, Excel, backup e restauração.
10. Desinstalar e confirmar preservação de `ProgramData`.

## 12. Atualização e limites

- Atualização: repetir o procedimento da seção 9 e comparar banco, backups,
  chave e configurações antes/depois.
- A versão 0.1.0 foi instalada com sucesso no computador de destino. Evidências
  locais de build e homologação não são versionadas no repositório.
- Mudanças de documentação no repositório não alteram binários já gerados; um
  novo build deve ser validado antes de distribuição.

## 13. Limitações declaradas

- Windows 10 não foi validado separadamente; a referência validada é Windows 11
  x64.
- Executável e instalador não possuem assinatura digital; o Windows pode exibir
  alertas do SmartScreen ou do antivírus.
- Serviço Windows e inicialização automática não foram implementados.
- Backups não são replicados automaticamente para mídia externa.
- A janela de controle do servidor é um console; ela permanece disponível para
  status e encerramento com Ctrl+C.
- O fechamento pelo “X” da janela do console não foi validado; use Ctrl+C.
- A restauração substitui o banco inteiro; não há restauração parcial.

## 14. Pacote de entrega

O pacote independente para transferência é montado localmente em
`dist/entrega/SistemaCursos-Entrega-0.1.0/` com:

- `SistemaCursos-Setup-0.1.0.exe`;
- `SHA256SUMS.txt`;
- `LEIA-ME.txt`;
- `MANIFESTO.txt`;
- `Documentacao/` com PDFs de Manual de Operação, Instalação, Backup e
  Restauração e Recuperação.

O pacote não é versionado no Git e não contém código-fonte, ambiente virtual,
banco de desenvolvimento, dados reais, logs de teste nem instalador antigo. Os
documentos para o usuário final são gerados a partir de
`docs/MANUAL-OPERACAO.md`, `docs/INSTALACAO-USUARIO.md`,
`docs/GUIA-BACKUP-RESTAURACAO.md` e `docs/RECUPERACAO.md`.
