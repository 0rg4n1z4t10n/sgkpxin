# Every base package except those marked broken (their downloads are gone).
let
  pkgs = import ../../. { noVersioning = true; noDefaulting = true; };
in
  builtins.toJSON ( builtins.filter ( name: !( pkgs.${ name }.meta.broken or false ) ) ( builtins.attrNames pkgs ) )
