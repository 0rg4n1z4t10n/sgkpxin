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
    description = "Made for people. Built for productivity.";
    longDescription = ''
      Connect the right people, find anything you need and automate the rest.
      That's work in Slack, your productivity platform.
    '';
    homepage = "https://slack.com";
    downloadPage = "https://slack.com/downloads";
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

  pname = "slack";
  version = vars.version;
  src = fetchurl {
    url = vars.url or "https://downloads.slack-edge.com/releases/macos/${vars.version}/prod/${vars.arch}/Slack-${vars.version}-macOS.dmg";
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

    mv -vf './Slack.app' "''${out}/Applications"
    makeWrapper "''${out}/Applications/Slack.app/Contents/MacOS/Slack" "''${out}/bin/${pname}"

    runHook postInstall
  '';
  dontFixup = true;
}
