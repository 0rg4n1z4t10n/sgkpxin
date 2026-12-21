{ stdenv
, lib
, fetchurl
, undmg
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
    undmg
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

  pname = "adguard";
  version = vars.version;
  src = fetchurl {
    url = "https://static.adtidy.org/mac/release/AdGuard-${version}.dmg";
    hash = vars.hash;
  };

  unpackPhase = ''
    runHook preUnpack

    undmg '${src}'

    xar -vxf './AdGuard.pkg'

    zcat -vf './app.pkg/Payload' | cpio -vi

    runHook postUnpack
  '';
  dontPatch = true;
  dontConfigure = true;
  dontBuild = true;
  dontCheck = true;
  installPhase = ''
    runHook preInstall

    mkdir -vp "''${out}/"{'Applications','bin'}

    mv -vf './Adguard.app' "''${out}/Applications"
    makeWrapper "''${out}/Applications/Adguard.app/Contents/MacOS/Adguard" "''${out}/bin/adguard"

    runHook postInstall
  '';
  dontFixup = true;
}
