#Requires -Version 5.1
<#
.SYNOPSIS
  EN: Installs Claude Usage Monitor to %LOCALAPPDATA%\ClaudeUsageMonitor without admin rights.
  ES: Instala Claude Usage Monitor en %LOCALAPPDATA%\ClaudeUsageMonitor sin permisos de administrador.
#>

param(
    [string]$InstallDir = "$env:LOCALAPPDATA\ClaudeUsageMonitor",
    [switch]$Startup,
    [switch]$Desktop,
    [switch]$Uninstall
)

$AppName   = "Claude Usage Monitor"
$VbsName   = "run_hidden.vbs"
$StartMenu = "$env:APPDATA\Microsoft\Windows\Start Menu\Programs\$AppName"

function Stop-ClaudeUsageMonitorProcesses {
    param([string]$TargetDir)

    $resolvedTarget = $TargetDir
    if (Test-Path -LiteralPath $TargetDir) {
        $resolvedTarget = (Resolve-Path -LiteralPath $TargetDir).Path
    }
    $escapedTarget = [Regex]::Escape($resolvedTarget)

    Get-CimInstance Win32_Process -Filter "Name = 'python.exe' OR Name = 'pythonw.exe'" |
        Where-Object {
            $_.CommandLine -and
            $_.CommandLine -match $escapedTarget -and
            $_.CommandLine -match "main\.py"
        } |
        ForEach-Object {
            Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue
        }
}

# EN: Remove only this app's files and Python processes.
# ES: Elimina solo archivos y procesos Python de esta aplicacion.
if ($Uninstall) {
    Write-Host "Uninstalling $AppName..."
    Stop-ClaudeUsageMonitorProcesses -TargetDir $InstallDir
    if (Test-Path $InstallDir)  { Remove-Item $InstallDir  -Recurse -Force }
    if (Test-Path $StartMenu)   { Remove-Item $StartMenu   -Recurse -Force }
    $desktopLnk = "$env:USERPROFILE\Desktop\$AppName.lnk"
    if (Test-Path $desktopLnk)  { Remove-Item $desktopLnk  -Force }
    $startupLnk = "$env:APPDATA\Microsoft\Windows\Start Menu\Programs\Startup\$AppName.lnk"
    if (Test-Path $startupLnk)  { Remove-Item $startupLnk  -Force }
    Write-Host "Done." -ForegroundColor Green
    return
}

# EN: Shortcut helper shared by Start Menu, Desktop, and Startup entries.
# ES: Helper de accesos directos usado por Inicio, Escritorio y arranque.
function New-Shortcut {
    param([string]$Path, [string]$Target, [string]$Args, [string]$WorkDir, [string]$Desc)
    $sh  = New-Object -ComObject WScript.Shell
    $lnk = $sh.CreateShortcut($Path)
    $lnk.TargetPath       = $Target
    $lnk.Arguments        = $Args
    $lnk.WorkingDirectory = $WorkDir
    $lnk.Description      = $Desc
    $lnk.Save()
}

# EN: The installer must be run from the source project directory.
# ES: El instalador debe ejecutarse desde la carpeta fuente del proyecto.
$src = $PSScriptRoot
if (-not (Test-Path "$src\main.py")) {
    Write-Error "Run Install.ps1 from the Claude Usage Monitor project directory."
    exit 1
}

# EN: Prefer pythonw.exe so the app runs without a console window.
# ES: Se prefiere pythonw.exe para ejecutar la app sin ventana de consola.
$pythonwCmd = Get-Command pythonw.exe -ErrorAction SilentlyContinue
$pythonw = if ($pythonwCmd) { $pythonwCmd.Source } else { $null }
if (-not $pythonw) {
    # EN: Fallback to common per-user Python installation paths.
    # ES: Respaldo con rutas comunes de instalaciones Python por usuario.
    $candidates = @(
        "$env:LOCALAPPDATA\Programs\Python\Python314\pythonw.exe",
        "$env:LOCALAPPDATA\Programs\Python\Python313\pythonw.exe",
        "$env:LOCALAPPDATA\Programs\Python\Python312\pythonw.exe",
        "$env:LOCALAPPDATA\Programs\Python\Python311\pythonw.exe",
        "$env:LOCALAPPDATA\Python\pythoncore-3.14-64\pythonw.exe"
    )
    $pythonw = $candidates | Where-Object { Test-Path $_ } | Select-Object -First 1
}
if (-not $pythonw) {
    Write-Error "pythonw.exe not found. Install Python 3.10+ from python.org."
    exit 1
}
Write-Host "Using Python: $pythonw"

# EN: Copy only runtime files; remove stale package folders first.
# ES: Copia solo archivos de ejecucion; limpia paquetes antiguos antes.
Write-Host "Installing to: $InstallDir"
$items = @("main.py", "icon_gen.py", "widget.py", "requirements.txt", "run_hidden.vbs", "run.bat", "collectors", "hooks", "icons")
New-Item -ItemType Directory -Force -Path $InstallDir | Out-Null
foreach ($dir in @("collectors","hooks","icons")) {
    $destDir = Join-Path $InstallDir $dir
    if (Test-Path -LiteralPath $destDir) {
        Remove-Item -LiteralPath $destDir -Recurse -Force
    }
}
foreach ($item in $items) {
    $itemPath = Join-Path $src $item
    if (-not (Test-Path -LiteralPath $itemPath)) { continue }
    if (Test-Path -LiteralPath $itemPath -PathType Container) {
        Copy-Item -LiteralPath $itemPath -Destination $InstallDir -Recurse -Force
    } else {
        Copy-Item -LiteralPath $itemPath -Destination $InstallDir -Force
    }
}
Write-Host "Files copied."

# EN: Install dependencies into the Python selected for this user.
# ES: Instala dependencias en el Python seleccionado para este usuario.
Write-Host "Installing Python dependencies..."
$python = $pythonw -replace 'pythonw\.exe$','python.exe'
& $python -m pip install --quiet -r "$InstallDir\requirements.txt"
Write-Host "Dependencies installed."

# EN: Create Start Menu shortcuts for launch and uninstall.
# ES: Crea accesos del menu Inicio para iniciar y desinstalar.
New-Item -ItemType Directory -Force -Path $StartMenu | Out-Null
$wscript = "$env:SystemRoot\System32\wscript.exe"
$vbsArgs = "//B `"$InstallDir\$VbsName`""
New-Shortcut -Path "$StartMenu\$AppName.lnk" `
             -Target $wscript -Args $vbsArgs -WorkDir $InstallDir -Desc $AppName
New-Shortcut -Path "$StartMenu\Uninstall $AppName.lnk" `
             -Target "powershell.exe" `
             -Args "-ExecutionPolicy Bypass -File `"$InstallDir\Install.ps1`" -Uninstall" `
             -WorkDir $InstallDir -Desc "Uninstall $AppName"
Write-Host "Start Menu shortcut created."

# EN: Optional Desktop shortcut.
# ES: Acceso directo opcional en el Escritorio.
if ($Desktop) {
    New-Shortcut -Path "$env:USERPROFILE\Desktop\$AppName.lnk" `
                 -Target $wscript -Args $vbsArgs -WorkDir $InstallDir -Desc $AppName
    Write-Host "Desktop shortcut created."
}

# EN: Optional Windows Startup shortcut.
# ES: Acceso directo opcional para iniciar con Windows.
if ($Startup) {
    $startupDir = "$env:APPDATA\Microsoft\Windows\Start Menu\Programs\Startup"
    New-Shortcut -Path "$startupDir\$AppName.lnk" `
                 -Target $wscript -Args $vbsArgs -WorkDir $InstallDir -Desc $AppName
    Write-Host "Startup entry created."
}

# EN: Keep a copy inside the install dir so the uninstaller shortcut works.
# ES: Guarda una copia en la instalacion para que funcione el acceso de desinstalar.
Copy-Item "$src\Install.ps1" -Destination "$InstallDir\Install.ps1" -Force

Write-Host ""
Write-Host "Installation complete!" -ForegroundColor Green
Write-Host "Launch: Start Menu > $AppName"
Write-Host "Or run: wscript //B `"$InstallDir\$VbsName`""
