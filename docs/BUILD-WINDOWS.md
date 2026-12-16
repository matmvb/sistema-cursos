# Build Windows — executável e instalador

Este documento descreve a geração dos artefatos Windows do SistemaCursos. Os
binários, instaladores e pacotes de entrega são gerados localmente e **não são
versionados neste repositório**. Para desenvolvimento e testes, consulte
[`DEVELOPMENT.md`](DEVELOPMENT.md) e [`TESTING.md`](TESTING.md).

## 1. Ambiente de build

- Windows x64. A referência validada é Windows 11 x64; o Windows 10 não foi
  validado separadamente.
- Python **3.12.x x64** para o ambiente de build (com PyInstaller 6.11.1).
- **NSIS 3.13** (`makensis.exe`) para o instalador.
- Dependências fixadas em `requirements-build.txt`.

O NSIS pode ser obtido no projeto oficial e usado de forma portátil. O script de
build procura `makensis.exe` em `NSIS_HOME`, no PATH e nos diretórios padrão de
instalação. Também é possível informar o caminho com `-NsisHome`.

O instalador usa compactação **Zlib** (`SetCompressor zlib`), sem LZMA e sem
plugins de terceiros. O script utiliza recursos nativos do NSIS (`nsExec` e
`nsDialogs`). Consulte a licença do NSIS e de suas dependências antes de
redistribuir os binários gerados.

## 2. Gerar executável e instalador

Na raiz do projeto, em um PowerShell no Windows:

```powershell
.\build\windows\build.ps1
```

Ou:

```bat
build\windows\build.bat
```

O modo completo:

1. Confere arquivos obrigatórios (`SistemaCursos.spec`, assets, script NSIS e
   `build_checks.py`).
2. Cria/reutiliza `.venv-build` e instala `requirements-build.txt`.
3. Executa PyInstaller com `SistemaCursos.spec`.
4. Valida respostas de `--version` e `--urls` do executável.
5. Preserva instalador anterior com sufixo `.old-...`.
6. Compila `installer\sistema-cursos.nsi` com NSIS.
7. Valida tamanhos/artefatos com `build/windows/build_checks.py`.
8. Registra versões efetivas em `build/windows/versions.local.txt`.

Saídas geradas:

```text
dist\SistemaCursos\SistemaCursos.exe
dist\SistemaCursos\_internal\...
dist\installer\SistemaCursos-Setup-0.1.0.exe
```

Esses caminhos estão no `.gitignore` e não devem ser adicionados ao repositório.

### Somente executável

```powershell
.\build\windows\build.ps1 -SkipInstaller
```

Nesse modo o instalador não é produzido e o resultado é um build parcial.

### Caminho próprio do NSIS

```powershell
.\build\windows\build.ps1 -NsisHome "C:\caminho\para\NSIS"
```

## 3. Comandos manuais

Com o ambiente `.venv-build` e o NSIS instalados:

```powershell
.\.venv-build\Scripts\python.exe -m PyInstaller --clean --noconfirm SistemaCursos.spec
.\.venv-build\Scripts\python.exe build\windows\build_checks.py --exe .\dist\SistemaCursos\SistemaCursos.exe --skip-installer
makensis.exe /INPUTCHARSET UTF8 /NOCONFIG /WX installer\sistema-cursos.nsi
.\.venv-build\Scripts\python.exe build\windows\build_checks.py --exe .\dist\SistemaCursos\SistemaCursos.exe --installer .\dist\installer\SistemaCursos-Setup-0.1.0.exe
```

O `SistemaCursos.spec` empacota o `launcher.py`, templates, arquivos estáticos,
migrações Alembic, `tzdata`, ReportLab, openpyxl, Uvicorn e Alembic em modo
`onedir`. O `.spec` não inclui banco, backups, logs, `secret.key` nem dados de
teste.

## 4. O que o instalador faz

O script `installer/sistema-cursos.nsi`:

- exige Windows x64 e elevação administrativa (`requireAdministrator`);
- instala em `C:\Program Files\SistemaCursos` por padrão, preservando diretório
  escolhido em instalações anteriores;
- copia executável, recursos, documentos de suporte e scripts operacionais;
- cria `C:\ProgramData\SistemaCursos` e subpastas com permissão de modificação
  para usuários comuns;
- cria atalhos no menu Iniciar para abrir o sistema, verificar o servidor, abrir
  o manual, remover dados permanentemente e desinstalar;
- oferece atalho opcional na área de trabalho e abertura do sistema ao final,
  ambos desmarcados por padrão;
- verifica se `SistemaCursos.exe` está em execução antes de instalar, atualizar
  ou desinstalar, sem encerrar processos;
- registra a desinstalação em
  `HKLM\Software\Microsoft\Windows\CurrentVersion\Uninstall\SistemaCursos`;
- não cria regras de firewall nem configurações de rede;
- preserva os dados em `ProgramData` na desinstalação normal; a remoção dos dados
  é feita separadamente pelo atalho `Remover dados permanentemente`, com
  confirmação `APAGAR`.

O instalador inclui os documentos referenciados em `installer/sistema-cursos.nsi`;
todos devem existir no repositório. Alterações no script do instalador só devem
ser feitas com revisão e testes no Windows; o binário validado não é modificado
por mudanças posteriores de documentação do repositório.

## 5. Validação após o build

Antes de distribuir artefatos gerados:

- execute a suíte de testes e o Ruff;
- execute `alembic check` em diretório isolado;
- teste o executável com `--version`, `--urls` e `--no-browser`;
- valide instalação limpa em Windows x64, criação de dados separados em
  `ProgramData`, atalhos, primeira execução, backup/restauração, atualização,
  desinstalação preservando dados e reinstalação;
- confirme que o instalador não criou regras de firewall;
- registre os hashes dos artefatos gerados fora do repositório.

Limitações conhecidas: os binários não possuem assinatura digital; o Windows
pode exibir alertas do SmartScreen/antivírus. Windows 10 não foi validado
separadamente. O encerramento recomendado do servidor é Ctrl+C na janela de
controle; o fechamento pelo “X” do console não foi validado.

Consulte também [`../build/windows/README.md`](../build/windows/README.md).
