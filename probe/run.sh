# For every base package and darwin system, check that its download still exists.
for SYS in aarch64-darwin x86_64-darwin; do
  nix-instantiate --eval --strict --json -E "let p = import <nixpkgs> { system = \"$SYS\"; config.allowUnfree = true; }; s = import ./. { pkgs = p; noVersioning = true; noDefaulting = true; }; in builtins.mapAttrs (n: v: let u = builtins.tryEval (builtins.head v.src.urls); in if u.success then u.value else \"?\") s" 2>/dev/null \
    | jq -r 'to_entries[] | "\(.key) \(.value)"' | while read -r N U; do
      C=$(curl -sSIL -o /dev/null -m 60 -w '%{http_code}' "$U" 2>/dev/null)
      [ "$C" = 200 ] || echo "$SYS $N $C $U"
    done
done
echo done
