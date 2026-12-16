# Build Windows — Sistema de Gestão de Cursos

Este diretório contém os scripts de empacotamento. O build deve ser executado em
**Windows x64** (referência validada: Windows 11 x64), com Python 3.12 x64 e
**NSIS 3.13** (`makensis.exe`). O build não é um processo cruzado: PyInstaller e
NSIS precisam rodar no Windows de build.

**Referência de ferramentas:** Windows 11 x64, Python 3.12.10, PyInstaller
6.11.1 e NSIS 3.13. A versão 0.1.0 foi concluída e instalada com sucesso em
ambiente Windows de destino. Executáveis, instaladores e pacotes de entrega são
gerados localmente e não são versionados no repositório. Consulte
[`docs/BUILD-WINDOWS.md`](../../docs/BUILD-WINDOWS.md) para o guia completo.

## 1. Build completo

```powershell
.\build\windows\build.ps1
```

Ou:

```bat
build\windows\build.bat
```

Se o NSIS estiver em um diretório próprio:

```powershell
.\build\windows\build.ps1 -NsisHome "C:\caminho\para\NSIS"
```

Também é aceito `NSIS_HOME` no ambiente, `makensis.exe` no PATH ou os
diretórios padrão de instalação do NSIS.

O script:

1. Confere os arquivos obrigatórios, incluindo `installer\sistema-cursos.nsi`.
2. Cria/reutiliza `.venv-build`.
3. Instala as dependências fixadas.
4. Detecta o NSIS (`makensis.exe`) no `NSIS_HOME`, PATH ou diretórios padrão.
5. Gera o executável com PyInstaller.
6. **Falha com código de saída diferente de zero** se o NSIS não estiver
   disponível no modo completo.
7. Move o instalador de destino anterior para um nome `.old-...` antes de
   compilar, evitando que um arquivo antigo seja confundido com o novo.
8. Compila o instalador NSIS com Zlib.
9. Valida executável e instalador com `build_checks.py`.
10. Registra as versões em `build/windows/versions.local.txt`.

Saídas:

```text
dist\SistemaCursos\SistemaCursos.exe
dist\installer\SistemaCursos-Setup-0.1.0.exe
```

## 2. Build somente do executável

Use quando o NSIS ainda não estiver instalado ou quando for necessário validar
apenas o executável:

```powershell
.\build\windows\build.ps1 -SkipInstaller
```

Ou:

```bat
build\windows\build.bat -SkipInstaller
```

Nesse modo:

- somente o executável é gerado;
- o instalador **não** é produzido;
- se existir um instalador antigo, ele é preservado com nome `.old-...` e o
  script avisa que **não** pertence a este build;
- o resultado é apresentado como **build parcial**, não como build completo.

## 3. Gerar o instalador manualmente

Com `makensis.exe` 3.13 disponível:

```powershell
makensis.exe /INPUTCHARSET UTF8 /NOCONFIG /WX installer\sistema-cursos.nsi
```

O instalador será gravado em `dist\installer\SistemaCursos-Setup-0.1.0.exe`.
O script lê o executável já existente em `dist\SistemaCursos`; não é necessário
reconstruí-lo.

### NSIS e licenciamento

- Versão de referência: **NSIS 3.13** (arquivo oficial `nsis-3.13.zip` do
  projeto NSIS no SourceForge).
- Licença do NSIS e plugins incluídos: zlib/libpng, compatível com uso
  comercial. O módulo LZMA (CPL 1.0) não é utilizado.
- Compactação definida com `SetCompressor zlib`.
- Plugins usados: somente os padrões `nsExec` e `nsDialogs`.
- O script inclui `MUI2`, `LogicLib`, `nsDialogs` e `x64`.

## 4. Validação mínima antes de entregar

- Executar `pytest` na suíte completa.
- Executar `ruff check` no código e nos scripts Python.
- Executar `alembic check`.
- Validar estaticamente o script NSIS antes de compilar.
- Testar o executável com `--version`, `--urls` e `--no-browser`.
- Confirmar o painel local diretamente, sem login.
- Instalar em máquina Windows limpa.
- Confirmar `C:\Program Files\SistemaCursos`.
- Confirmar criação de `C:\ProgramData\SistemaCursos`.
- Abrir pelo atalho e confirmar que o navegador abre automaticamente.
- Cadastrar dados fictícios.
- Reiniciar o computador e confirmar persistência.
- Confirmar que a porta 8000 não responde em outros computadores.
- Testar PDF, Excel, backup, restauração e rollback.
- Testar atualização, desinstalação e reinstalação.
- Desinstalar e confirmar que `ProgramData` foi preservado.

Consulte `docs/CHECKLIST-IMPLANTACAO.md`,
`docs/HOMOLOGACAO-COMPUTADOR-B.md` e `docs/RECUPERACAO.md` para os roteiros de
destino e recuperação.

## 5. Atualização

1. Feche o servidor no computador de destino com Ctrl+C.
2. Faça um backup manual.
3. Execute o novo instalador sobre a instalação existente (mesma chave de
   desinstalação `SistemaCursos` e mesmo diretório salvo em
   `HKLM\Software\SistemaCursos`).
4. O instalador substitui apenas arquivos de `Program Files`.
5. `ProgramData` (banco, backups, logs, segredo e configurações) é preservado.
6. Abra o servidor e confirme `/healthz` e a revisão do schema.

O banco é migrado pelo Alembic na inicialização.
