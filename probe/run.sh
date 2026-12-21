echo "install-nix outcome: $OUTCOME"; uname -a; sw_vers
command -v nix && nix --version
echo "NIX_PATH=$NIX_PATH"
make -C ./hack/workflows/ test-x86_64 ATTR=jetbrains-goland 2>&1 | tail -40
