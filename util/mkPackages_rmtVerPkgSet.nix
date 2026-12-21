{ pkgs
, ...
}:

let
  consts = import ./consts.nix { };

  readOr = import ./readOr.nix { };

  stdenv = pkgs.${ consts.stdenv };

  # Old versions are imported from the commit that recorded them. A full git
  # checkout of this repository serves them locally; anything else (a channel
  # tarball, a shallow clone, a copy in the Nix store) fetches the commit from
  # GitHub instead.
  gitURL =
    if ( builtins.pathExists ../.git ) && !( builtins.pathExists ../.git/shallow ) then (
      ../.
    ) else (
      consts.gitURL
    );

  pkgsAt = gitRev:
    import ( builtins.fetchGit { url = gitURL; rev = gitRev; } ) { inherit pkgs; };

  versAS = package:
    let
      plat = stdenv.hostPlatform.system;
      vers = builtins.fromJSON ( readOr ../pkgs/${ builtins.replaceStrings [ consts.varSep ] [ consts.pthSep ] package }/vers.json "{}" );
    in
      ( vers.x86_64-darwin or { } ) // ( vers.universal-darwin or { } ) // ( vers.${ plat } or { } );

  rmtVer = package: ver: rev:
    rec {
      name = "${ package }${ consts.verSep }${ ver }";
      value = ( pkgsAt rev ).${ name };
    };

  rmtVerPkgSet = package:
    pkgs.lib.attrsets.mapAttrsToList ( rmtVer package ) ( versAS package );
in

rmtVerPkgSet
