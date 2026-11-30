; Faster PC - Inno Setup script
; Produces dist\Faster-PC-Setup.exe from the single-file PyInstaller build (dist\FasterPC.exe).
;
; Build order (see .github/workflows/build-windows.yml and build_exe.bat):
;   1) pyinstaller --noconfirm --clean faster_pc.spec      -> dist\FasterPC.exe
;   2) iscc packaging\installer.iss                        -> dist\Faster-PC-Setup.exe
;
; NOTE: keep MyAppVersion / MyAppExeName in sync with src\version.py and faster_pc.spec.

#define MyAppName "Faster PC"
#define MyAppVersion "2.1.0"
#define MyAppPublisher "Yousef Alhamzy"
#define MyAppURL "https://github.com/yswef/Faster-PC"
; faster_pc.spec builds a ONE-FILE executable named "FasterPC" (no space).
#define MyAppExeName "FasterPC.exe"

[Setup]
AppId={{8F4B2C1D-3E5A-4B9C-9D1E-7A6B5C4D3E2F}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppVerName={#MyAppName} {#MyAppVersion}
AppPublisher={#MyAppPublisher}
AppPublisherURL={#MyAppURL}
AppSupportURL={#MyAppURL}
AppUpdatesURL={#MyAppURL}
DefaultDirName={autopf}\{#MyAppName}
DefaultGroupName={#MyAppName}
AllowNoIcons=yes
; The official icon (same file faster_pc.spec embeds into the exe).
SetupIconFile=..\assets\app_icon.ico
UninstallDisplayIcon={app}\{#MyAppExeName}
LicenseFile=..\LICENSE
OutputDir=..\dist
OutputBaseFilename=Faster-PC-Setup
Compression=lzma
SolidCompression=yes
WizardStyle=modern
; FasterPC.exe is built with uac_admin=True, so the installer needs admin as well.
PrivilegesRequired=admin

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked

[Files]
; Single-file build: there is no "dist\Faster PC\" folder, only dist\FasterPC.exe.
Source: "..\dist\FasterPC.exe"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\LICENSE"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{group}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"
Name: "{group}\{cm:UninstallProgram,{#MyAppName}}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#MyAppExeName}"; Description: "{cm:LaunchProgram,{#StringChange(MyAppName, '&', '&&')}}"; Flags: nowait postinstall skipifsilent
