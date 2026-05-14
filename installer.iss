; EN: Inno Setup installer for the source distribution.
; ES: Instalador Inno Setup para la distribucion desde codigo fuente.
; EN: Requires Python 3.10+ on the target machine.
; ES: Requiere Python 3.10+ en el equipo destino.

#define AppName "Claude Usage Monitor"
#define AppVersion "1.0.0"
#define AppPublisher "Tomas Meza"

[Setup]
AppId={{A3F2C891-7B44-4D3E-9A12-6E8D5F0C1234}
AppName={#AppName}
AppVersion={#AppVersion}
AppPublisher={#AppPublisher}
DefaultDirName={localappdata}\{#AppName}
DefaultGroupName={#AppName}
OutputDir=installer_output
OutputBaseFilename=ClaudeUsageMonitor_Setup_{#AppVersion}
Compression=lzma2/ultra64
SolidCompression=yes
WizardStyle=modern
; EN: No admin rights required; installs to %LOCALAPPDATA%.
; ES: No requiere permisos de administrador; instala en %LOCALAPPDATA%.
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "startup";    Description: "Start automatically with Windows"; Flags: unchecked
Name: "desktopicon"; Description: "Create a &desktop shortcut";       Flags: unchecked

[Files]
; EN: Core app files.
; ES: Archivos principales de la app.
Source: "main.py";          DestDir: "{app}"; Flags: ignoreversion
Source: "icon_gen.py";      DestDir: "{app}"; Flags: ignoreversion
Source: "widget.py";        DestDir: "{app}"; Flags: ignoreversion
Source: "requirements.txt"; DestDir: "{app}"; Flags: ignoreversion
Source: "run_hidden.vbs";   DestDir: "{app}"; Flags: ignoreversion
Source: "run.bat";          DestDir: "{app}"; Flags: ignoreversion
; EN: Runtime packages.
; ES: Paquetes de ejecucion.
Source: "collectors\*.py";  DestDir: "{app}\collectors"; Flags: ignoreversion
Source: "hooks\*.py";       DestDir: "{app}\hooks";      Flags: ignoreversion
; EN: Visual assets.
; ES: Recursos visuales.
Source: "icons\*";          DestDir: "{app}\icons";      Flags: ignoreversion recursesubdirs

[Run]
; EN: Install Python dependencies silently.
; ES: Instala dependencias de Python en silencio.
Filename: "{cmd}"; Parameters: "/c python -m pip install --quiet -r ""{app}\requirements.txt"""; \
    Flags: runhidden waituntilterminated; \
    StatusMsg: "Installing Python dependencies..."
; EN: Launch after installation unless running in silent mode.
; ES: Inicia despues de instalar salvo en modo silencioso.
Filename: "{sys}\wscript.exe"; Parameters: "//B ""{app}\run_hidden.vbs"""; \
    WorkingDir: "{app}"; \
    Description: "Launch {#AppName} now"; \
    Flags: nowait postinstall skipifsilent

[UninstallRun]
Filename: "powershell.exe"; \
    Parameters: "-NoProfile -ExecutionPolicy Bypass -Command ""Get-CimInstance Win32_Process -Filter 'Name = ''python.exe'' OR Name = ''pythonw.exe''' | Where-Object { $_.CommandLine -like '*{app}\main.py*' } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }"""; \
    Flags: runhidden

[Icons]
Name: "{group}\{#AppName}"; \
    Filename: "{sys}\wscript.exe"; \
    Parameters: "//B ""{app}\run_hidden.vbs"""; \
    WorkingDir: "{app}"
Name: "{group}\Uninstall {#AppName}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\{#AppName}"; \
    Filename: "{sys}\wscript.exe"; \
    Parameters: "//B ""{app}\run_hidden.vbs"""; \
    WorkingDir: "{app}"; \
    Tasks: desktopicon
Name: "{userstartup}\{#AppName}"; \
    Filename: "{sys}\wscript.exe"; \
    Parameters: "//B ""{app}\run_hidden.vbs"""; \
    WorkingDir: "{app}"; \
    Tasks: startup

[UninstallDelete]
Type: filesandordirs; Name: "{app}"
