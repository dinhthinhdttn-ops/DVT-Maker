; Inno Setup script. Built by CI: ISCC /DAppVersion=x.y.z /DSrc=<dist folder> installer\dvt.iss
#ifndef AppVersion
  #define AppVersion "0.1.1"
#endif
#ifndef Src
  #define Src "..\dist\DVT Maker"
#endif

[Setup]
AppId={{CEF7A6B8-8DF5-41EA-B3C6-0CE4C85D658E}
AppName=DVT Maker
AppVersion={#AppVersion}
AppPublisher=DVT
DefaultDirName={autopf}\DVT Maker
DefaultGroupName=DVT Maker
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputDir=..\dist
OutputBaseFilename=DVT-Maker-Setup-{#AppVersion}
SetupIconFile=dvt.ico
UninstallDisplayIcon={app}\DVT Maker.exe
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
DisableProgramGroupPage=yes
CloseApplications=yes

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"

[InstallDelete]
; old program files only (the bundled Python and the app code); videos, models and settings are in the data folder
Type: filesandordirs; Name: "{app}\_internal"

[Files]
Source: "{#Src}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\DVT Maker"; Filename: "{app}\DVT Maker.exe"
Name: "{autodesktop}\DVT Maker"; Filename: "{app}\DVT Maker.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\DVT Maker.exe"; Description: "{cm:LaunchProgram,DVT Maker}"; Flags: nowait postinstall skipifsilent

; Videos, models and settings live in the data folder (D:\DVT Maker or C:\DVT Maker) and are kept on uninstall.
