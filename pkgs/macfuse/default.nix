{ stdenv
, lib
, fetchurl
, _7zz
, xar
, cpio
, makeWrapper
}:

let
  data = builtins.fromJSON ( builtins.readFile ./vars.json );
  plat = stdenv.hostPlatform.system;
  vars = data.${plat} or ( data.universal-darwin or ( data.x86_64-darwin or ( throw "${plat} is not supported" )));
in

stdenv.mkDerivation rec {
  nativeBuildInputs = [
    _7zz
    xar
    cpio
    makeWrapper
  ];
  meta = with lib; {
    description = "Ultimate adblock";
    longDescription = ''
      AdGuard is an ultra-efficient ad blocker for Safari. It will not only
      remove annoying ads but also secure your privacy with advanced tracking
      protection.
    '';
    homepage = "https://adguard.com";
    downloadPage = "https://adguard.com/adguard-mac/overview.html";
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

  pname = "macfuse";
  version = vars.version;
  src = fetchurl {
    url = "https://github.com/osxfuse/osxfuse/releases/download/macfuse-${version}/macfuse-${version}.dmg";
    hash = vars.hash;
  };

  unpackPhase = ''
    runHook preUnpack

    # macFUSE 5 ships an APFS disk image, which undmg can't read; 7-Zip reads both APFS and HFS+
    7zz x -snld '${src}'

    xar -vxf "$(find . -maxdepth 3 -name 'Install macFUSE.pkg' -print -quit)"

    zcat -vf './Core.pkg/Payload' | cpio -vi
    zcat -vf './PreferencePane.pkg/Payload' | cpio -vi

    runHook postUnpack
  '';
  dontPatch = true;
  dontConfigure = true;
  dontBuild = true;
  dontCheck = true;
  installPhase = ''
    runHook preInstall

    mkdir -vp "''${out}/"{'Library/'{'Filesystems','Frameworks','PreferencePanes'},'usr/local'}

    # Core.pkg
    mv -vf './Library/Filesystems/macfuse.fs' "''${out}/Library/Filesystems"
    mv -vf './Library/Frameworks/macFUSE.framework' "''${out}/Library/Frameworks"
    # macFUSE 5 no longer ships the OSXFUSE compatibility framework
    [ ! -e './Library/Frameworks/OSXFUSE.framework' ] || mv -vf './Library/Frameworks/OSXFUSE.framework' "''${out}/Library/Frameworks"
    mv -vf './usr/local/'* "''${out}/usr/local"

    # PreferencePane.pkg
    mv -vf './Library/PreferencePanes/macFUSE.prefPane' "''${out}/Library/PreferencePanes"

    runHook postInstall
  '';
  dontFixup = true;
}
