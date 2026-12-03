; EarsDesk installer - per-user install, no admin required.
; Build the app first with build.bat, then compile this file with ISCC.

#define MyAppName "EarsDesk"
#define MyAppVersion "1.0.0"
#define MyAppPublisher "EarsDesk"
#define MyAppURL "https://github.com/topofarasakatower/EarsDesk"
#define MyAppExeName "EarsDesk.exe"

[Setup]
AppId={{7C4E2A1B-9D3F-4B6A-8E21-5F0C9A7D3B64}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppVerName={#MyAppName} {#MyAppVersion}
AppPublisher={#MyAppPublisher}
AppPublisherURL={#MyAppURL}
AppSupportURL={#MyAppURL}
AppUpdatesURL={#MyAppURL}/releases
DefaultDirName={autopf}\EarsDesk
DefaultGroupName=EarsDesk
DisableProgramGroupPage=yes
LicenseFile=..\LICENSE
OutputDir=..\installer
OutputBaseFilename=EarsDesk-Setup-{#MyAppVersion}
SetupIconFile=..\assets\earsdesk.ico
UninstallDisplayIcon={app}\{#MyAppExeName}
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0.22000
CloseApplications=yes
RestartApplications=no
VersionInfoVersion=1.0.0.0
VersionInfoCompany=EarsDesk
VersionInfoDescription=EarsDesk Setup
VersionInfoProductName=EarsDesk
VersionInfoProductVersion=1.0.0

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "Create a desktop shortcut"; GroupDescription: "Additional icons:"
Name: "autostart"; Description: "Start EarsDesk with Windows"; GroupDescription: "Startup:"; Flags: unchecked

[Files]
Source: "..\dist\EarsDesk\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\EarsDesk"; Filename: "{app}\{#MyAppExeName}"; IconFilename: "{app}\{#MyAppExeName}"
Name: "{autodesktop}\EarsDesk"; Filename: "{app}\{#MyAppExeName}"; IconFilename: "{app}\{#MyAppExeName}"; Tasks: desktopicon

[Registry]
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"; ValueType: string; ValueName: "EarsDesk"; ValueData: """{app}\{#MyAppExeName}"""; Flags: uninsdeletevalue; Tasks: autostart

[Run]
Filename: "{app}\{#MyAppExeName}"; Description: "Launch EarsDesk"; Flags: nowait postinstall skipifsilent
