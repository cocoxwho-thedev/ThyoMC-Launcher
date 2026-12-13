; CxW X Thyo distribution installer. Compile only the explicitly staged programs.

#ifndef AppVersion

  #define AppVersion "0.2.0"

#endif

#ifndef NumericVersion

  #define NumericVersion "0.2.0.0"

#endif

#ifndef InstallerAppId

  #define InstallerAppId "{{7DA81F8A-49B8-46B2-A651-2DEB33B761D2}"

#endif

#ifndef PayloadDir

  #error PayloadDir must name the staged CxW X Thyo folder

#endif

#ifndef BuildOutputDir

  #error BuildOutputDir must name the installer output folder

#endif



[Setup]

AppId={#InstallerAppId}

AppName=CxW X Thyo

AppVersion={#AppVersion}

AppPublisher=CxW X Thyo

AppPublisherURL=https://github.com/kkerneldev/CxW-Rust-System

AppSupportURL=https://github.com/kkerneldev/CxW-Rust-System/issues

AppUpdatesURL=https://github.com/kkerneldev/CxW-Rust-System/releases

DefaultDirName={localappdata}\Programs\CxW X Thyo

DefaultGroupName=CxW X Thyo

DisableProgramGroupPage=yes

PrivilegesRequired=lowest

ArchitecturesAllowed=x64compatible

ArchitecturesInstallIn64BitMode=x64compatible

OutputDir={#BuildOutputDir}

OutputBaseFilename=CxW X Thyo-{#AppVersion}-windows-x64-setup

SetupIconFile=..\icons\cxw_x_thyo.ico

UninstallDisplayIcon={app}\cxw-x-thyo-launcher.exe

VersionInfoVersion={#NumericVersion}

Compression=lzma2

SolidCompression=yes

WizardStyle=modern

LicenseFile={#PayloadDir}\LICENSE

CloseApplications=yes

RestartApplications=no



[Languages]

Name: "english"; MessagesFile: "compiler:Default.isl"

Name: "russian"; MessagesFile: "compiler:Languages\Russian.isl"



[Tasks]

Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked



[Files]

Source: "{#PayloadDir}\cxw-x-thyo-launcher.exe"; DestDir: "{app}"; Flags: ignoreversion

Source: "{#PayloadDir}\cxw-x-thyo.exe"; DestDir: "{app}"; Flags: ignoreversion

Source: "{#PayloadDir}\LICENSE"; DestDir: "{app}"; Flags: ignoreversion

Source: "{#PayloadDir}\THIRD_PARTY_NOTICES.md"; DestDir: "{app}"; Flags: ignoreversion

Source: "{#PayloadDir}\elyby-account.md"; DestDir: "{app}"; Flags: ignoreversion

Source: "{#PayloadDir}\README.txt"; DestDir: "{app}"; Flags: ignoreversion



[Icons]

Name: "{autoprograms}\CxW X Thyo"; Filename: "{app}\cxw-x-thyo-launcher.exe"; WorkingDir: "{app}"

Name: "{autodesktop}\CxW X Thyo"; Filename: "{app}\cxw-x-thyo-launcher.exe"; WorkingDir: "{app}"; Tasks: desktopicon



[Run]

Filename: "{app}\cxw-x-thyo-launcher.exe"; Description: "{cm:LaunchProgram,CxW X Thyo}"; Flags: nowait postinstall skipifsilent

