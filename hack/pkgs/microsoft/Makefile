# ALL := 365 autoupdate onedrive skype visual-studio visual-studio-code
ALL := company-portal excel office-licensing-helper onenote outlook powerpoint remote-desktop teams/2 word skype-for-business
all: $(addprefix ../../../pkgs/microsoft-,$(addsuffix /vars.json,$(ALL)))
.PHONY: all

../../../pkgs/%/conf.json:
	CONF='$@' ./conf.sh

../../../pkgs/%/vars.json: ../../../pkgs/%/conf.json
	CONF='$<' VARS='$@' ./vars.sh
