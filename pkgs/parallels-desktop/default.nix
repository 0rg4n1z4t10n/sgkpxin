{ stdenv
, lib
, fetchurl
, undmg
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
    makeWrapper
  ];
  meta = with lib; {
    description = "Run Windows applications";
    longDescription = ''
      Parallels Desktop® App Store Edition is a fast, easy and powerful
      application for running Windows both on a Mac with Apple M-series chips
      and a Mac with an Intel processor - all without rebooting.
    '';
    homepage = "https://parallels.com/products/desktop/";
    downloadPage = "https://parallels.com/products/desktop/download/";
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

  pname = "parallels-desktop";
  version = vars.version;
  src = fetchurl {
    url = "https://download.parallels.com/desktop/v${lib.versions.major version}/${version}/ParallelsDesktop-${version}.dmg";
    hash = vars.hash;
  };

  unpackPhase = ''
    runHook preUnpack

    undmg '${src}'

    runHook postUnpack
  '';
  dontPatch = true;
  dontConfigure = true;
  dontBuild = true;
  dontCheck = true;
  installPhase = ''
    runHook preInstall

    mkdir -vp "''${out}/"{'Applications','bin'}

    mv -vf './Parallels Desktop.app' "''${out}/Applications"
    makeWrapper "''${out}/Applications/Parallels Desktop.app/Contents/MacOS/prl_client_app" "''${out}/bin/${pname}"

    runHook postInstall
  '';
  dontFixup = true;
}
