ALL := clion/classic clion/nova datagrip dataspell dotmemory dottrace gateway goland intellij-idea/community intellij-idea/ultimate mps phpstorm pycharm/community pycharm/professional rider rubymine rustrover toolbox webstorm
all: $(addprefix ../../../pkgs/jetbrains-,$(addsuffix /vars.json,$(ALL)))
.PHONY: all

../../../pkgs/%/conf.json:
	CONF='$@' ./conf.sh

../../../pkgs/%/vars.json: ../../../pkgs/%/conf.json
	CONF='$<' VARS='$@' ./vars.sh
