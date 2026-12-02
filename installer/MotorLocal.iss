#define AppName "MotorLocal"
#define AppVersion "0.1.0"
[Setup]
AppId={{8E2D25A7-6B37-4A9A-9D01-0E9A0F0B0101}
AppName={#AppName}
AppVersion={#AppVersion}
DefaultDirName={autopf}\MotorLocal
DefaultGroupName=MotorLocal
OutputDir=..\dist\installer
OutputBaseFilename=MotorLocal_Instalador
ArchitecturesInstallIn64BitMode=x64
Compression=lzma
SolidCompression=yes
WizardStyle=modern
SetupIconFile=..\src\motorlocal\assets\motorlocal.ico
PrivilegesRequired=admin
[Files]
Source: "..\dist\MotorLocal\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
[Icons]
Name: "{group}\MotorLocal"; Filename: "{app}\MotorLocal.exe"
Name: "{autodesktop}\MotorLocal"; Filename: "{app}\MotorLocal.exe"
; Los datos de usuario se guardan en LocalAppData y no se eliminan por defecto.
