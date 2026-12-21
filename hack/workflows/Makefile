# Used by the workflows in .github/workflows/. A change here, in default.nix or
# in util/ makes the next push to master test every package on both archs.

all:
.PHONY: all

arch.json: arch.nix
	nix eval --show-trace --write-to ./arch.json -f ./arch.nix

attr.json: attr.nix
	./attr.sh

clean:
	rm -fv ./arch.json ./attr.json
.PHONY: clean

bump:
	./bump.sh
.PHONY: bump

# Merges a tested bump branch into the default branch with a merge commit.
# Never squash or rebase: vers.json files point at the branch's commit hashes.
merge:
	./merge.sh '$(BRANCH)' '$(SHA)'
.PHONY: merge

ATTR ?=
SYSTEM ?= $(shell nix eval --impure --raw --expr 'builtins.currentSystem')
PKGS ?= import <nixpkgs> { system = "$(SYSTEM)"; }
test:
	nix-build ../../. --show-trace --no-out-link --arg pkgs '$(PKGS)' -A '$(ATTR)'
.PHONY: test

test-aarch64:
	$(MAKE) test ATTR='$(ATTR)' SYSTEM='aarch64-darwin'
.PHONY: test-aarch64

test-x86_64:
	$(MAKE) test ATTR='$(ATTR)' SYSTEM='x86_64-darwin'
.PHONY: test-x86_64
