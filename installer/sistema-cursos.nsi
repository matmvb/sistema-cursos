; Instalador Windows (NSIS) — Sistema de Gestão de Cursos
; Instala binários em Program Files e preserva dados em %PROGRAMDATA%\SistemaCursos.

Unicode True

!include "MUI2.nsh"
!include "LogicLib.nsh"
!include "nsDialogs.nsh"
!include "x64.nsh"

!define APP_NAME "Sistema de Gestão de Cursos"
!define APP_VERSION "0.1.0"
!define APP_PUBLISHER "Sistema de Gestão de Cursos"
!define APP_EXE "SistemaCursos.exe"
!define APP_KEY "Software\SistemaCursos"
!define UNINSTALL_KEY "Software\Microsoft\Windows\CurrentVersion\Uninstall\SistemaCursos"
!define STARTMENU_DIR "Sistema de Gestão de Cursos"
!define DATA_FOLDER_NAME "SistemaCursos"
!define UNINSTALLER_NAME "Uninstall.exe"
!define APP_REG_ROOT HKLM

Name "${APP_NAME}"
Caption "${APP_NAME} — Instalação"
OutFile "..\dist\installer\SistemaCursos-Setup-${APP_VERSION}.exe"

InstallDir "$PROGRAMFILES64\SistemaCursos"
RequestExecutionLevel admin

SetCompressor zlib
BrandingText "${APP_NAME} ${APP_VERSION}"

VIProductVersion "0.1.0.0"
VIAddVersionKey /LANG=1046 "ProductName" "${APP_NAME}"
VIAddVersionKey /LANG=1046 "ProductVersion" "${APP_VERSION}"
VIAddVersionKey /LANG=1046 "FileVersion" "${APP_VERSION}"
VIAddVersionKey /LANG=1046 "FileDescription" "Instalador do ${APP_NAME}"
VIAddVersionKey /LANG=1046 "CompanyName" "${APP_PUBLISHER}"
VIAddVersionKey /LANG=1046 "LegalCopyright" "${APP_PUBLISHER}"
VIAddVersionKey /LANG=1046 "InternalName" "SistemaCursos-Setup"
VIAddVersionKey /LANG=1046 "OriginalFilename" "SistemaCursos-Setup-${APP_VERSION}.exe"

; Interface
!define MUI_ABORTWARNING
!define MUI_ICON "..\assets\SistemaCursos.ico"
!define MUI_UNICON "..\assets\SistemaCursos.ico"

!define MUI_WELCOMEPAGE_TITLE "Bem-vindo à instalação do ${APP_NAME}"
!define MUI_WELCOMEPAGE_TEXT "Este assistente instalará o ${APP_NAME} neste computador.$\r$\n$\r$\nO programa é instalado em C:\Program Files\SistemaCursos por padrão. Os dados, backups, logs e configurações ficam em %PROGRAMDATA%\SistemaCursos e são preservados nas atualizações e na desinstalação normal.$\r$\n$\r$\nClique em Avançar para continuar."
!define MUI_DIRECTORYPAGE_TEXT_TOP "Escolha a pasta onde os arquivos do programa serão instalados. O banco de dados e os backups não ficam nesta pasta."
!define MUI_FINISHPAGE_TITLE "Instalação concluída"
!define MUI_FINISHPAGE_TEXT "${APP_NAME} foi instalado.$\r$\n$\r$\nUse o atalho Abrir SistemaCursos no menu Iniciar para começar."
!define MUI_FINISHPAGE_RUN "$INSTDIR\${APP_EXE}"
!define MUI_FINISHPAGE_RUN_TEXT "Abrir o SistemaCursos agora"
!define MUI_FINISHPAGE_RUN_NOTCHECKED

!define MUI_UNCONFIRMPAGE_TEXT_TOP "A desinstalação removerá os arquivos do programa, os atalhos e o registro de desinstalação. Os dados em %PROGRAMDATA%\SistemaCursos (banco, backups, logs, chave e configurações) serão preservados."

; Páginas
!insertmacro MUI_PAGE_WELCOME
!insertmacro MUI_PAGE_DIRECTORY
Page custom OptionsPage OptionsPageLeave
!insertmacro MUI_PAGE_INSTFILES
!insertmacro MUI_PAGE_FINISH

!insertmacro MUI_UNPAGE_CONFIRM
!insertmacro MUI_UNPAGE_INSTFILES
!insertmacro MUI_UNPAGE_FINISH

; Idioma
!insertmacro MUI_LANGUAGE "PortugueseBR"

Var DataDir
Var DesktopShortcutCheckbox
Var DesktopShortcut

Function .onInit
  SetRegView 64
  SetShellVarContext all

  ${IfNot} ${RunningX64}
    MessageBox MB_ICONSTOP "Este instalador requer Windows x64." /SD IDOK
    SetErrorLevel 2
    Abort
  ${EndIf}

  ; Mantém o diretório de uma instalação anterior quando o usuário não escolheu outro.
  ReadRegStr $0 ${APP_REG_ROOT} "${APP_KEY}" "InstallDir"
  ${If} $0 != ""
  ${AndIf} $INSTDIR == "$PROGRAMFILES64\SistemaCursos"
    StrCpy $INSTDIR $0
  ${EndIf}

  ; Não instala por cima de um servidor em execução.
  nsExec::ExecToStack '"$SYSDIR\cmd.exe" /C tasklist /FI "IMAGENAME eq ${APP_EXE}" /NH | find /I "${APP_EXE}" >nul'
  Pop $0
  Pop $1
  ${If} $0 == "0"
    MessageBox MB_ICONSTOP "O servidor está em execução. Feche a janela do servidor antes de instalar ou atualizar." /SD IDOK
    SetErrorLevel 2
    Abort
  ${EndIf}
FunctionEnd

Function OptionsPage
  !insertmacro MUI_HEADER_TEXT "Opções adicionais" "Escolha se deseja criar um atalho na área de trabalho."
  nsDialogs::Create 1018
  Pop $0
  ${If} $0 == error
    Abort
  ${EndIf}
  ${NSD_CreateCheckbox} 0 0u 100% 12u "Criar atalho na área de trabalho"
  Pop $DesktopShortcutCheckbox
  ${NSD_SetState} $DesktopShortcutCheckbox ${BST_UNCHECKED}
  nsDialogs::Show
FunctionEnd

Function OptionsPageLeave
  ${NSD_GetState} $DesktopShortcutCheckbox $DesktopShortcut
FunctionEnd

Section "SistemaCursos" SecMain
  SectionIn RO
  SetShellVarContext all
  SetRegView 64

  ; Programas: somente binários, documentação de suporte e scripts operacionais.
  SetOutPath "$INSTDIR"
  File /r "..\dist\SistemaCursos\*"

  SetOutPath "$INSTDIR\scripts"
  File "scripts\diagnostico-instalado.bat"
  File "scripts\remover-dados.bat"

  SetOutPath "$INSTDIR\docs"
  File "..\docs\MANUAL-OPERACAO.md"
  File "..\docs\INSTALACAO-WINDOWS.md"
  File "..\docs\CHECKLIST-IMPLANTACAO.md"
  File "..\docs\HOMOLOGACAO-COMPUTADOR-B.md"
  File "..\docs\RECUPERACAO.md"
  File "..\docs\BACKUP.md"

  SetOutPath "$INSTDIR"

  ; Dados persistentes em %PROGRAMDATA%\SistemaCursos, separados do programa.
  ReadEnvStr $DataDir "PROGRAMDATA"
  ${If} $DataDir == ""
    ; No contexto "all", $APPDATA corresponde a CSIDL_COMMON_APPDATA (ProgramData).
    StrCpy $DataDir "$APPDATA"
  ${EndIf}
  StrCpy $DataDir "$DataDir\${DATA_FOLDER_NAME}"

  CreateDirectory "$DataDir"
  CreateDirectory "$DataDir\backups"
  CreateDirectory "$DataDir\backups\automaticos"
  CreateDirectory "$DataDir\backups\manuais"
  CreateDirectory "$DataDir\logs"
  CreateDirectory "$DataDir\temp"

  ; Permite que usuários comuns usem o banco, backups e logs sem elevação.
  DetailPrint "Ajustando permissões da pasta de dados..."
  nsExec::ExecToStack '"$SYSDIR\icacls.exe" "$DataDir" /grant "*S-1-5-32-545:(OI)(CI)M" /T /C /Q'
  Pop $0
  Pop $1
  ${If} $0 != "0"
    DetailPrint "Aviso: não foi possível ajustar todas as permissões da pasta de dados ($0)."
  ${EndIf}

  ; Registro de desinstalação e localização da instalação.
  WriteUninstaller "$INSTDIR\${UNINSTALLER_NAME}"
  WriteRegStr ${APP_REG_ROOT} "${APP_KEY}" "InstallDir" "$INSTDIR"
  WriteRegStr ${APP_REG_ROOT} "${APP_KEY}" "Version" "${APP_VERSION}"
  WriteRegStr ${APP_REG_ROOT} "${UNINSTALL_KEY}" "DisplayName" "${APP_NAME}"
  WriteRegStr ${APP_REG_ROOT} "${UNINSTALL_KEY}" "DisplayVersion" "${APP_VERSION}"
  WriteRegStr ${APP_REG_ROOT} "${UNINSTALL_KEY}" "Publisher" "${APP_PUBLISHER}"
  WriteRegStr ${APP_REG_ROOT} "${UNINSTALL_KEY}" "InstallLocation" "$INSTDIR"
  WriteRegStr ${APP_REG_ROOT} "${UNINSTALL_KEY}" "DisplayIcon" "$INSTDIR\${APP_EXE},0"
  WriteRegStr ${APP_REG_ROOT} "${UNINSTALL_KEY}" "UninstallString" "$\"$INSTDIR\${UNINSTALLER_NAME}$\""
  WriteRegStr ${APP_REG_ROOT} "${UNINSTALL_KEY}" "QuietUninstallString" "$\"$INSTDIR\${UNINSTALLER_NAME}$\" /S"
  WriteRegDWORD ${APP_REG_ROOT} "${UNINSTALL_KEY}" "NoModify" 1
  WriteRegDWORD ${APP_REG_ROOT} "${UNINSTALL_KEY}" "NoRepair" 1

  ; Atalhos no menu Iniciar (mesmo grupo do instalador anterior).
  CreateDirectory "$SMPROGRAMS\${STARTMENU_DIR}"
  CreateShortCut "$SMPROGRAMS\${STARTMENU_DIR}\Abrir SistemaCursos.lnk" "$INSTDIR\${APP_EXE}" "" "$INSTDIR\${APP_EXE}"
  CreateShortCut "$SMPROGRAMS\${STARTMENU_DIR}\Verificar servidor.lnk" "$INSTDIR\scripts\diagnostico-instalado.bat" "" "$INSTDIR\scripts\diagnostico-instalado.bat"
  CreateShortCut "$SMPROGRAMS\${STARTMENU_DIR}\Manual de operação.lnk" "$WINDIR\notepad.exe" "$\"$INSTDIR\docs\MANUAL-OPERACAO.md$\"" "$INSTDIR\docs\MANUAL-OPERACAO.md"
  CreateShortCut "$SMPROGRAMS\${STARTMENU_DIR}\Remover dados permanentemente.lnk" "$INSTDIR\scripts\remover-dados.bat" "" "$INSTDIR\scripts\remover-dados.bat"
  CreateShortCut "$SMPROGRAMS\${STARTMENU_DIR}\Desinstalar ${APP_NAME}.lnk" "$INSTDIR\${UNINSTALLER_NAME}" "" "$INSTDIR\${UNINSTALLER_NAME}"

  ; Atalho opcional na área de trabalho (desmarcado por padrão).
  ${If} $DesktopShortcut == 1
    CreateShortCut "$DESKTOP\${APP_NAME}.lnk" "$INSTDIR\${APP_EXE}" "" "$INSTDIR\${APP_EXE}"
  ${EndIf}
SectionEnd

Function un.onInit
  SetRegView 64
  SetShellVarContext all

  ; Não desinstala com o servidor em execução.
  nsExec::ExecToStack '"$SYSDIR\cmd.exe" /C tasklist /FI "IMAGENAME eq ${APP_EXE}" /NH | find /I "${APP_EXE}" >nul'
  Pop $0
  Pop $1
  ${If} $0 == "0"
    MessageBox MB_ICONSTOP "O servidor está em execução. Feche a janela do servidor antes de desinstalar." /SD IDOK
    SetErrorLevel 2
    Abort
  ${EndIf}
FunctionEnd

Section "Uninstall"
  SetShellVarContext all
  SetRegView 64

  ; Remove somente atalhos e arquivos do programa. Os dados em
  ; %PROGRAMDATA%\SistemaCursos são preservados intencionalmente.
  Delete "$DESKTOP\${APP_NAME}.lnk"
  Delete "$SMPROGRAMS\${STARTMENU_DIR}\Abrir SistemaCursos.lnk"
  Delete "$SMPROGRAMS\${STARTMENU_DIR}\Verificar servidor.lnk"
  Delete "$SMPROGRAMS\${STARTMENU_DIR}\Manual de operação.lnk"
  Delete "$SMPROGRAMS\${STARTMENU_DIR}\Remover dados permanentemente.lnk"
  Delete "$SMPROGRAMS\${STARTMENU_DIR}\Desinstalar ${APP_NAME}.lnk"
  RMDir "$SMPROGRAMS\${STARTMENU_DIR}"

  DeleteRegKey ${APP_REG_ROOT} "${UNINSTALL_KEY}"
  DeleteRegKey ${APP_REG_ROOT} "${APP_KEY}"

  RMDir /r "$INSTDIR"
SectionEnd
