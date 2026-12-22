; XiaoEr Oracle Docker DB Tool - Inno Setup installer script
; Build with:  ISCC.exe installer\XiaoEr-Oracle-DB-Tool.iss   (from the project root, after the EXE is built)
; Output:      installer\output\XiaoEr-Oracle-DB-Tool-Setup-2.0.0.exe

#define MyAppName "XiaoEr Oracle Docker DB Tool"
#define MyAppShortName "XiaoEr Oracle DB Tool"
#define MyAppVersion "2.0.0"
#define MyAppPublisher "NEKOFLY"
#define MyAppExeName "XiaoEr-Oracle-DB-Tool.exe"

[Setup]
; Stable id: keep the same GUID so upgrades replace the previous version
AppId={{6E2F1B7A-3C4D-4E5F-9A8B-2D1C0F7E6B53}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppVerName={#MyAppName} {#MyAppVersion}
AppPublisher={#MyAppPublisher}
AppComments=Power by NEKOFLY
DefaultDirName={localappdata}\Programs\XiaoEr Oracle DB Tool
DefaultGroupName={#MyAppShortName}
DisableProgramGroupPage=yes
; Per-user install: config.json is written beside the EXE, which needs write access
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
OutputDir=output
OutputBaseFilename=XiaoEr-Oracle-DB-Tool-Setup-{#MyAppVersion}
SetupIconFile=..\assets\icon.ico
UninstallDisplayIcon={app}\{#MyAppExeName}
UninstallDisplayName={#MyAppName}
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0
VersionInfoVersion={#MyAppVersion}
VersionInfoCompany={#MyAppPublisher}
VersionInfoProductName={#MyAppName}
VersionInfoDescription={#MyAppName} installer

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "Create a &desktop shortcut"; GroupDescription: "Shortcuts:"; Flags: unchecked

[Files]
Source: "..\dist\{#MyAppExeName}"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\README.md"; DestDir: "{app}"; Flags: ignoreversion isreadme

[Icons]
Name: "{group}\{#MyAppShortName}"; Filename: "{app}\{#MyAppExeName}"; IconFilename: "{app}\{#MyAppExeName}"
Name: "{group}\Uninstall {#MyAppShortName}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\{#MyAppShortName}"; Filename: "{app}\{#MyAppExeName}"; IconFilename: "{app}\{#MyAppExeName}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#MyAppExeName}"; Description: "Launch {#MyAppName}"; Flags: nowait postinstall skipifsilent
