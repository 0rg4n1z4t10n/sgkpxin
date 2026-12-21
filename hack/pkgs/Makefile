VENDORS := edge jetbrains microsoft misc onedrive

all: $(VENDORS)
.PHONY: all

# One target per vendor, so `make -k` keeps going when a vendor feed fails.
$(VENDORS):
	$(MAKE) -BC ./$@/ all
.PHONY: $(VENDORS)
