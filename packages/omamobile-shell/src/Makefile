# SPDX-License-Identifier: MIT
# Build the native sd-bus session watchers for omamobile-shell.

CC ?= cc
CFLAGS ?= -O2 -Wall -Wextra -fno-plt -D_FORTIFY_SOURCE=2
LDFLAGS ?=
LDLIBS ?= -lsystemd
BUILDDIR ?= build

BINS := $(addprefix $(BUILDDIR)/,omamobile-call-watch omamobile-cell-watch omamobile-doubletap omamobile-osk-watch)

.PHONY: all clean

all: $(BINS)

$(BUILDDIR):
	mkdir -p $(BUILDDIR)

$(BUILDDIR)/omamobile-%: %.c common.h | $(BUILDDIR)
	$(CC) $(CPPFLAGS) $(CFLAGS) -o $@ $< $(LDFLAGS) $(LDLIBS)

clean:
	rm -rf $(BUILDDIR)
