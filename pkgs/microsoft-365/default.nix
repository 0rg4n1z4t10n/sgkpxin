{ stdenv
, lib
, fetchurl
, xar
, cpio
, envsubst
, makeWrapper
}:

let
  data = builtins.fromJSON ( builtins.readFile ./vars.json );
  plat = stdenv.hostPlatform.system;
  vars = data.${plat} or ( data.universal-darwin or ( data.x86_64-darwin or ( throw "${plat} is not supported" )));

  molhLabel = "com.microsoft.office.licensingV2.helper";
  molhAppleScript = ''
    #!/usr/bin/osascript

    repeat with v in {"Excel", "OneNote", "Outlook", "PowerPoint", "Word"}
      tell application ("Microsoft " & v) to if running then quit
    end repeat

    try
      alias "Macintosh HD:Library:PrivilegedHelperTools:${molhLabel}"
    on error number -1728
      do shell script "touch '/Library/PrivilegedHelperTools/${molhLabel}' 2>&1" with administrator privileges without altering line endings
    end try

    try
      do shell script "launchctl bootout \"gui/$(id -u)/${molhLabel}\" 2>&1" without altering line endings
    on error number 3
    end try

    do shell script "launchctl load -w ''\'''${out}/Library/LaunchAgents/${molhLabel}.plist' 2>&1" without altering line endings
  '';
in

stdenv.mkDerivation rec {
  nativeBuildInputs = [
    xar
    cpio
    envsubst
    makeWrapper
  ];
  meta = with lib; {
    description = "Word, Excel, PowerPoint & More";
    longDescription = ''
      Microsoft 365 is the ultimate everyday productivity app that helps you
      create, edit, and share on the go. With Word, Excel, and PowerPoint all in
      one app, Microsoft 365 is the destination for creating and editing
      documents on the fly when you need them most.
    '';
    homepage = "https://microsoft.com/office";
    downloadPage = "https://aka.ms/office-install";
    license = with licenses; [
      unfree
    ];
    sourceProvenance = with sourceTypes; [
      binaryNativeCode
    ];
    platforms = with platforms; [
      "aarch64-darwin"
      "x86_64-darwin"
    ];
  };

  pname = "microsoft-365";
  version = vars.version;
  src = fetchurl {
    url = vars.url or "https://officecdn.microsoft.com/pr/${vars.guid}/MacAutoupdate/Microsoft_365_and_Office_${version}_BusinessPro_Installer.pkg";
    hash = vars.hash;
  };

  unpackPhase = ''
    runHook preUnpack

    xar -vxf '${src}'

    for APP in Excel OneNote Outlook PowerPoint Word
    do
      zcat -vf "./Microsoft_''${APP}_Internal.pkg/Payload" | cpio -vi
    done

    zcat -vf './OneDrive.pkg/Payload' | cpio -vi

    zcat -vf './Office_fonts.pkg/Payload' | cpio -vi
    zcat -vf './Office_frameworks.pkg/Payload' | cpio -vi
    zcat -vf './Office_proofing.pkg/Payload' | cpio -vi

    # zcat -vf './Office16_all_autoupdate.pkg/Payload' | cpio -vi

    zcat -vf './Office16_all_licensing.pkg/Payload' | cpio -vi

    # newer installers no longer bundle Teams
    [ ! -e "./Teams_osx_app.pkg/Payload" ] || zcat -vf "./Teams_osx_app.pkg/Payload" | cpio -vi

    runHook postUnpack
  '';
  patchPhase = ''
    runHook prePatch

    for APP in Excel OneNote Outlook PowerPoint Word
    do
      mkdir -vp "./Microsoft ''${APP}.app/Contents/"{'Frameworks','Resources/DFonts','SharedSupport/Proofing Tools'}

      for FONT in './DFonts/'*
      do
        BASENAME="$(basename "''${FONT}")"
        ln -vfs "''${out}/Library/Fonts/''${BASENAME}" "./Microsoft ''${APP}.app/Contents/Resources/DFonts"
      done

      for FRAMEWORK in './Frameworks/'*
      do
        BASENAME="$(basename "''${FRAMEWORK}")"
        ln -vfs "''${out}/Library/Frameworks/''${BASENAME}" "./Microsoft ''${APP}.app/Contents/Frameworks"
      done

      for PROOFING_TOOL in './Proofing Tools/'*
      do
        BASENAME="$(basename "''${PROOFING_TOOL}")"
        ln -vfs "''${out}/Library/Application Support/com.microsoft.office.proofing/''${BASENAME}" "./Microsoft ''${APP}.app/Contents/SharedSupport/Proofing Tools"
      done
    done

    # not every installer ships a launch daemon
    if [ -d './Library/LaunchDaemons' ] && [ -n "$(ls -A './Library/LaunchDaemons')" ]
    then
      substituteInPlace './Library/LaunchDaemons/'* --replace '>/' ">''${out}/"
      mv -vf './Library/Launch'{'Daemons','Agents'}
    fi

    runHook postPatch
  '';
  dontConfigure = true;
  buildPhase = ''
    runHook preBuild

    envsubst <<< "''${molhAppleScript}" > './microsoft-office-licensing-helper'
    chmod +x './microsoft-office-licensing-helper'

    runHook postBuild
  '';
  dontCheck = true;
  installPhase = ''
    runHook preInstall

    mkdir -vp "''${out}/"{'Applications','Library/'{'Application Support/com.microsoft.office.proofing','Fonts','Frameworks','LaunchAgents','PrivilegedHelperTools'},'bin'}

    for APP in Excel OneNote Outlook PowerPoint Word
    do
      mv -vf "./Microsoft ''${APP}.app" "''${out}/Applications"
      makeWrapper "''${out}/Applications/Microsoft ''${APP}.app/Contents/MacOS/Microsoft ''${APP}" "''${out}/bin/microsoft-$(awk '{ print tolower($0); }' <<< "''${APP}")"
    done

    mv -vf './OneDrive.app' "''${out}/Applications"
    makeWrapper "''${out}/Applications/OneDrive.app/Contents/MacOS/OneDrive" "''${out}/bin/onedrive"

    mv -vf './DFonts/'* "''${out}/Library/Fonts"
    mv -vf './Frameworks/'* "''${out}/Library/Frameworks"
    mv -vf './Proofing Tools/'* "''${out}/Library/Application Support/com.microsoft.office.proofing"

    for DIR in 'LaunchAgents' 'PrivilegedHelperTools'
    do
      [ ! -d "./Library/''${DIR}" ] || find "./Library/''${DIR}" -mindepth 1 -maxdepth 1 -exec cp -vf {} "''${out}/Library/''${DIR}" ';'
    done
    cp -vf './microsoft-office-licensing-helper' "''${out}/bin"

    if [ -e './Microsoft Teams.app' ]
    then
      mv -vf './Microsoft Teams.app' "''${out}/Applications"
      makeWrapper "''${out}/Applications/Microsoft Teams.app/Contents/MacOS/Teams" "''${out}/bin/microsoft-teams"
    fi

    runHook postInstall
  '';
  dontFixup = true;

  inherit molhAppleScript;
}
