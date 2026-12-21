{ stdenv
, lib
, fetchurl
, unzip
, makeWrapper
}:

let
  data = builtins.fromJSON ( builtins.readFile ./vars.json );
  plat = stdenv.hostPlatform.system;
  vars = data.${plat} or ( data.universal-darwin or ( data.x86_64-darwin or ( throw "${plat} is not supported" )));
in

stdenv.mkDerivation rec {
  nativeBuildInputs = [
    unzip
    makeWrapper
  ];
  meta = with lib; {
    description = "Code editing. Redefined.";
    longDescription = ''
      Visual Studio Code is a lightweight but powerful source code editor which
      runs on your desktop and is available for Windows, macOS and Linux. It
      comes with built-in support for JavaScript, TypeScript and Node.js and has
      a rich ecosystem of extensions for other languages and runtimes (such as
      C++, C#, Java, Python, PHP, Go, .NET).
    '';
    homepage = "https://code.visualstudio.com";
    downloadPage = "https://code.visualstudio.com/Download";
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

  pname = "visual-studio-code";
  version = vars.version;
  src = fetchurl {
    url = "https://update.code.visualstudio.com/${vars.version}/${vars.arch}/stable";
    hash = vars.hash;
  };

  unpackPhase = ''
    runHook preUnpack

    unzip '${src}'

    runHook postUnpack
  '';
  dontPatch = true;
  dontConfigure = true;
  dontBuild = true;
  dontCheck = true;
  installPhase = ''
    runHook preInstall

    mkdir -vp "''${out}/"{'Applications','bin'}

    mv -vf './Visual Studio Code.app' "''${out}/Applications"
    # the main binary was renamed from Electron to Code
    MACOS="''${out}/Applications/Visual Studio Code.app/Contents/MacOS"
    MAIN="''${MACOS}/Code"
    [ -e "''${MAIN}" ] || MAIN="''${MACOS}/Electron"
    makeWrapper "''${MAIN}" "''${out}/bin/${pname}"

    for BIN in "''${out}/Applications/Visual Studio Code.app/Contents/Resources/app/bin/"*
    do
      # app/bin also holds files that aren't programs (copilot-shim); wrap only executables
      [ -f "''${BIN}" ] && [ -x "''${BIN}" ] || continue
      BASENAME="$(basename "''${BIN}")"
      makeWrapper "''${BIN}" "''${out}/bin/''${BASENAME}"
    done

    runHook postInstall
  '';
  dontFixup = true;
}
