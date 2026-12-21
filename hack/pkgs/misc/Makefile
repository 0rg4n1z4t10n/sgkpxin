# Packages whose vendors have no feed shared with other packages: vars.py has
# one small check per package. A package without a vars.json yet is skipped.
ALL := adguard bitwarden gpg-suite macfuse microsoft-365 microsoft-visual-studio-code mozilla-firefox parallels-desktop slack sublime-text
all: $(addprefix ../../../pkgs/,$(addsuffix /vars.json,$(ALL)))
.PHONY: all

../../../pkgs/%/vars.json:
	python3 ./vars.py '$*' '$@'
