param(
    [switch]$SkipInstaller,
    [string]$NsisHome = $env:NSIS_HOME
)

# Build Windows x64 — execute no Windows de build. Não é necessário executar
# como administrador apenas para compilar.
$ErrorActionPreference = "Stop"

$Root = Resolve-Path (Join-Path $PSScriptRoot "..\..")
Set-Location $Root
$BuildStarted = Get-Date
Remove-Item "build\windows\versions.local.txt" -Force -ErrorAction SilentlyContinue

function Write-BuildVersions {
    @(
        "Windows: $([System.Environment]::OSVersion.VersionString)",
        "Python: $pyVersion",
        "PyInstaller: $pyiVersion",
        "NSIS: $nsisVersion",
        "Build em: $(Get-Date -Format 'yyyy-MM-dd HH:mm:ss zzz')"
    ) | Set-Content -Encoding UTF8 "build\windows\versions.local.txt"
}

function Move-OldInstaller {
    param([string]$Path)
    if (-not (Test-Path $Path)) { return }
    $stamp = Get-Date -Format "yyyyMMdd-HHmmss"
    $suffix = [guid]::NewGuid().ToString("N").Substring(0, 6)
    $old = Join-Path (Split-Path $Path) "SistemaCursos-Setup-0.1.0.old-$stamp-$suffix.exe"
    Move-Item -LiteralPath $Path -Destination $old -Force
    Write-Warning "Instalador anterior preservado em $old; ele NÃO pertence a este build."
}

try {
    Write-Host "=== Sistema de Gestão de Cursos — build Windows ==="
    foreach ($required in @("SistemaCursos.spec", "assets\SistemaCursos.ico", "installer\sistema-cursos.nsi", "build\windows\build_checks.py")) {
        if (-not (Test-Path $required)) { throw "Arquivo obrigatório não encontrado: $required" }
    }
    $python = Get-Command py -ErrorAction SilentlyContinue
    if (-not $python) {
        throw "Python Launcher 'py' não encontrado. Instale Python 3.12 x64."
    }

    if (-not (Test-Path ".venv-build\Scripts\python.exe")) {
        py -3.12 -m venv .venv-build
        if ($LASTEXITCODE -ne 0) { throw "Não foi possível criar o ambiente virtual de build." }
    }
    # Não leve bytecode/cache para o pacote.
    Get-ChildItem -Path "app" -Recurse -Directory -Filter "__pycache__" -ErrorAction SilentlyContinue |
        Remove-Item -Recurse -Force -ErrorAction SilentlyContinue
    $venvPython = Join-Path $Root ".venv-build\Scripts\python.exe"
    & $venvPython -m pip install --upgrade pip
    if ($LASTEXITCODE -ne 0) { throw "Falha ao atualizar o pip no ambiente de build." }
    & $venvPython -m pip install -r requirements-build.txt
    if ($LASTEXITCODE -ne 0) { throw "Falha ao instalar as dependências de build." }

    $pyVersion = & $venvPython -c "import sys; print(sys.version)"
    $pyiVersion = (& $venvPython -m pip show pyinstaller | Select-String '^Version:').ToString()
    $nsisVersion = "não instalado"
    $nsisCandidates = @()
    if ($NsisHome) { $nsisCandidates += (Join-Path $NsisHome "makensis.exe") }
    $nsisCandidates += @(
        (Get-Command makensis.exe -ErrorAction SilentlyContinue).Source,
        (Join-Path $env:ProgramFiles "NSIS\makensis.exe"),
        (Join-Path ${env:ProgramFiles(x86)} "NSIS\makensis.exe"),
        (Join-Path $env:LOCALAPPDATA "Programs\NSIS\makensis.exe")
    )
    $nsis = $nsisCandidates | Where-Object { $_ -and (Test-Path $_) } | Select-Object -First 1
    if ($nsis) {
        $nsisVersion = (& $nsis /VERSION).Trim()
    }
    $installer = Join-Path $Root "dist\installer\SistemaCursos-Setup-0.1.0.exe"

    if (-not $SkipInstaller -and -not $nsis) {
        Move-OldInstaller $installer
        throw "NSIS não encontrado. Instale NSIS 3.13 ou superior (makensis.exe) ou use -SkipInstaller para gerar somente o executável. Defina NSIS_HOME ou -NsisHome se necessário."
    }

    & $venvPython -m PyInstaller --clean --noconfirm SistemaCursos.spec
    if ($LASTEXITCODE -ne 0) { throw "PyInstaller falhou." }

    $exe = Join-Path $Root "dist\SistemaCursos\SistemaCursos.exe"
    if (-not (Test-Path $exe)) { throw "Executável não encontrado em $exe" }
    if ((Get-Item $exe).LastWriteTime -lt $BuildStarted.AddSeconds(-2)) {
        throw "O executável encontrado não corresponde a este build: $exe"
    }
    & $exe --version
    if ($LASTEXITCODE -ne 0) { throw "O executável gerado não respondeu a --version." }
    & $exe --urls
    if ($LASTEXITCODE -ne 0) { throw "O executável gerado não respondeu a --urls." }

    if ($SkipInstaller) {
        & $venvPython "build\windows\build_checks.py" --exe $exe --skip-installer
        if ($LASTEXITCODE -ne 0) { throw "Validação do executável falhou." }
        Move-OldInstaller $installer
        Write-BuildVersions
        Write-Host ""
        Write-Host "Build parcial concluído: somente o executável foi gerado."
        Write-Host "Instalador NÃO foi gerado neste build."
        Write-Host "Executável: $exe"
        exit 0
    }

    # Preserva o instalador anterior com outro nome; nunca deixa o alvo
    # esperado ser confundido com o resultado deste build.
    Move-OldInstaller $installer
    & $nsis /INPUTCHARSET UTF8 /NOCONFIG /WX "installer\sistema-cursos.nsi"
    if ($LASTEXITCODE -ne 0) { throw "NSIS falhou." }
    if (-not (Test-Path $installer)) { throw "Instalador não encontrado em $installer" }
    if ((Get-Item $installer).LastWriteTime -lt $BuildStarted.AddSeconds(-2)) {
        throw "O instalador encontrado não corresponde a este build: $installer"
    }

    & $venvPython "build\windows\build_checks.py" --exe $exe --installer $installer
    if ($LASTEXITCODE -ne 0) { throw "Validação dos artefatos falhou." }

    Write-BuildVersions
    Write-Host ""
    Write-Host "Build concluído."
    Write-Host "Executável: $exe"
    Write-Host "Instalador: $installer"
    Write-Host "Valide em uma máquina Windows limpa antes de entregar."
}
catch {
    Write-Error $_.Exception.Message
    exit 1
}
