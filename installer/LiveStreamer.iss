; Inno Setup script for LiveStreamer.
;
; Compiled by build_windows.ps1:
;
;     ISCC.exe /DAppVersion=1.0.0 installer\LiveStreamer.iss
;
; The result is release\LiveStreamer-Setup.exe, a standalone wizard that installs the
; application, its Qt runtime and its own copy of libVLC.  The end user needs neither
; Python nor a VLC installation.
;
; Design notes
; ------------
; * **The payload is whatever PyInstaller produced.**  The [Files] section copies the whole
;   ``dist\LiveStreamer`` tree verbatim; nothing here enumerates individual DLLs, because a
;   list that has to be maintained by hand is a list that will one day be missing a plugin.
; * **User data lives outside {app}.**  Settings, playback history, resume positions, logs
;   and the subtitle cache are written to ``%APPDATA%\LiveStreamer`` by the application
;   itself, so they are untouched by an upgrade and are *not* deleted by an uninstall
;   unless the user explicitly asks for that.
; * **No system-wide changes.**  No PATH entries, no file associations, no services, no
;   background processes.  The only registry key written is the standard uninstall entry
;   that every Windows application has.

#define AppName "LiveStreamer"
#define AppExeName "LiveStreamer.exe"
#define AppPublisher "LiveStreamer Project"
#define AppCopyright "Copyright (c) 2026 LiveStreamer Project"
; A stable AppId is what makes "install a newer version over an older one" an upgrade
; rather than a second parallel installation.  Never change this value.
#define AppId "{{6F1B2E4A-9C3D-4A57-9E82-1D5C7B0A3F64}"

; Overridable from the command line; the build script always passes AppVersion so that the
; installer version and the executable version come from the same place.
#ifndef AppVersion
  #define AppVersion "1.0.0"
#endif
#ifndef ProjectDir
  #define ProjectDir AddBackslash(SourcePath) + ".."
#endif

#define DistDir ProjectDir + "\dist\LiveStreamer"
#define IconFile ProjectDir + "\resources\logo.ico"
#define ReleaseDir ProjectDir + "\release"

[Setup]
AppId={#AppId}
AppName={#AppName}
AppVersion={#AppVersion}
AppVerName={#AppName} {#AppVersion}
AppPublisher={#AppPublisher}
AppCopyright={#AppCopyright}
VersionInfoVersion={#AppVersion}
VersionInfoCompany={#AppPublisher}
VersionInfoDescription={#AppName} Setup
VersionInfoProductName={#AppName}
VersionInfoProductVersion={#AppVersion}

; Section 7 of the release brief: a normal Windows application directory.  ``{autopf}``
; resolves to "C:\Program Files" for a machine-wide install and to
; "%LOCALAPPDATA%\Programs" for a per-user one, so the same script covers both without a
; hard-coded path.  The application itself never writes here, so it needs no elevation to
; run -- only the installer does.
DefaultDirName={autopf}\{#AppName}
DefaultGroupName={#AppName}
DisableProgramGroupPage=yes
AllowNoIcons=yes

; A machine-wide install needs elevation; a per-user install does not.  Offering the choice
; is what keeps the installer usable on a locked-down machine instead of simply failing.
PrivilegesRequired=admin
PrivilegesRequiredOverridesAllowed=dialog

; 64-bit only: the bundled Qt and libVLC runtimes are 64-bit builds.
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible

; Windows 10 or later, as the release targets Windows 10 64-bit and Windows 11 64-bit.
; Windows 11 reports itself as version 10.0 as well, so one check covers both.
MinVersion=10.0

OutputDir={#ReleaseDir}
OutputBaseFilename={#AppName}-Setup
SetupIconFile={#IconFile}
UninstallDisplayIcon={app}\{#AppExeName}
UninstallDisplayName={#AppName} {#AppVersion}
WizardStyle=modern
Compression=lzma2/max
SolidCompression=yes
; The payload is ~140 MB of libVLC plugins; the extra pass is worth the smaller download.
LZMANumBlockThreads=4

; An upgrade must be able to replace files that the running application holds open, so ask
; the user to close it (Restart Manager does the detection) instead of failing with
; "file in use" halfway through.
CloseApplications=yes
RestartApplications=no

; Nothing here touches the system outside the application's own directory and the standard
; uninstall registry key.
ChangesAssociations=no
ChangesEnvironment=no

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: checkedonce

[Files]
; The entire PyInstaller output: LiveStreamer.exe, the _internal payload (Qt, Python
; runtime, the LiveStreamer package) and the bundled vlc tree.
Source: "{#DistDir}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\{#AppName}"; Filename: "{app}\{#AppExeName}"; WorkingDir: "{app}"
Name: "{group}\{cm:UninstallProgram,{#AppName}}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\{#AppExeName}"; WorkingDir: "{app}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#AppExeName}"; Description: "{cm:LaunchProgram,{#AppName}}"; Flags: nowait postinstall skipifsilent

[InstallDelete]
; A fresh payload on every install, including an upgrade over an older version.  The
; libVLC plugin tree is versioned as a set: leaving a plugin DLL behind from a previous
; libvlccore can produce a player that loads, finds some modules and misbehaves on exactly
; one format -- the kind of fault that is very hard to diagnose from a user report.  Only
; the payload directory is removed; {app} itself, and everything outside it, is left alone.
Type: filesandordirs; Name: "{app}\_internal"
; Belt and braces: the bundled libVLC tree lives at {app}\_internal\vlc in the current
; layout and is already covered above, but an older package placed it at {app}\vlc.
Type: filesandordirs; Name: "{app}\vlc"

[UninstallDelete]
; PyInstaller's one-directory layout is fully described by the [Files] section, so nothing
; needs cleaning up beyond what the uninstaller already removes.  In particular the
; application data directory is NOT listed here: it is handled by the prompt in [Code],
; because a user who reinstalls should not silently lose their resume history.
Type: dirifempty; Name: "{app}"

[Code]
var
  RemoveUserDataOnUninstall: Boolean;

function GetUserDataDir(): String;
begin
  { Must match ConfigManager._discover_base_dir() in the application: %APPDATA%\LiveStreamer. }
  Result := ExpandConstant('{userappdata}\{#AppName}');
end;

{ Runs before the uninstaller removes anything.  Asking here -- rather than offering an
  option buried in the wizard -- is what makes "do not blindly delete user data" true: the
  default answer is No, so the safe outcome is the one a user gets by pressing Enter. }
function InitializeUninstall(): Boolean;
var
  Response: Integer;
  DataDir: String;
begin
  Result := True;
  RemoveUserDataOnUninstall := False;

  if UninstallSilent then
    Exit;

  DataDir := GetUserDataDir();
  if not DirExists(DataDir) then
    Exit;

  Response := MsgBox(
    'Your LiveStreamer settings, playback history and resume positions are stored in:'
    + #13#10 + #13#10 + DataDir + #13#10 + #13#10
    + 'These are kept by default, so that reinstalling LiveStreamer restores your '
    + 'library and continue-watching list.' + #13#10 + #13#10
    + 'Delete this user data as well?',
    mbConfirmation, MB_YESNO or MB_DEFBUTTON2);

  RemoveUserDataOnUninstall := (Response = IDYES);
end;

procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
var
  DataDir: String;
begin
  if CurUninstallStep <> usPostUninstall then
    Exit;

  { Only ever on an explicit "yes".  A silent uninstall (an unattended script, a
    management tool) therefore keeps the user's data: the brief's rule is that user data is
    not destroyed without a deliberate choice, and an automated uninstall cannot make one. }
  if not RemoveUserDataOnUninstall then
    Exit;

  DataDir := GetUserDataDir();
  if DirExists(DataDir) then
    DelTree(DataDir, True, True, True);
end;
