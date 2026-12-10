#define MyAppName "AROrders"
#ifndef MyAppVersion
  #define MyAppVersion "0.0.0-dev"
#endif
#define MyAppPublisher "AstroReflect"
#define MyAppExeName "AROrders.exe"
; до v1.1.24 програмата се казваше "AstroReflect Orders" (AstroReflectOrders.exe)
#define OldAppName "AstroReflect Orders"
#define OldExeName "AstroReflectOrders.exe"

[Setup]
; AppId е същият като на "AstroReflect Orders" - новата версия заменя старата инсталация
AppId={{7C7C8B7E-6C6E-4B7B-9C1A-ASTROREFLECT1}}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppPublisher={#MyAppPublisher}
DefaultDirName={autopf}\{#MyAppName}
; иначе би останала старата папка "AstroReflect Orders"
UsePreviousAppDir=no
DefaultGroupName={#MyAppName}
UsePreviousGroup=no
DisableProgramGroupPage=yes
OutputDir=..\dist_installer
OutputBaseFilename=AROrders-Setup-{#MyAppVersion}
Compression=lzma
SolidCompression=yes
WizardStyle=modern
SetupIconFile=..\resources\icon.ico
UninstallDisplayIcon={app}\{#MyAppExeName}
UninstallDisplayName={#MyAppName}
ArchitecturesInstallIn64BitMode=x64compatible

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"

[InstallDelete]
; старата инсталация под старото име: програма, деинсталатор, преки пътища
Type: files; Name: "{autopf}\{#OldAppName}\{#OldExeName}"
Type: files; Name: "{autopf}\{#OldAppName}\unins*.*"
Type: dirifempty; Name: "{autopf}\{#OldAppName}"
Type: filesandordirs; Name: "{autoprograms}\{#OldAppName}"
Type: files; Name: "{autodesktop}\{#OldAppName}.lnk"
Type: files; Name: "{app}\{#OldExeName}"
; старият (скрит от Windows) пряк път за деинсталиране
Type: files; Name: "{group}\Uninstall {#MyAppName}.lnk"

[Files]
Source: "..\dist\{#MyAppExeName}"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{group}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"
; Windows 10/11 скрива от менюто „Старт“ преки пътища с име „Uninstall …“ -
; затова името е на български
Name: "{group}\Деинсталирай {#MyAppName}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#MyAppExeName}"; Description: "{cm:LaunchProgram,{#MyAppName}}"; Flags: nowait postinstall skipifsilent
