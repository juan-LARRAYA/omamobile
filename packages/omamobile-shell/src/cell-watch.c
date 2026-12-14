/* SPDX-License-Identifier: MIT
 * omamobile-cell-watch, native: the same contract as omamobile-shell's Python
 * helper (/usr/bin/omamobile-cell-watch) for the status bar, in ~1 MB.
 *
 * Reads ModemManager's D-Bus API (org.freedesktop.ModemManager1, system bus;
 * --session for tests) and prints one JSON line per change:
 *   {"modem":true,"state":"registered","strength":75,"tech":"LTE","roaming":false,"data":false}
 * state: none, off, no-sim, locked, searching, registered, connected, failed.
 * data (only with a modem): omamobile-sit-data.service active where that unit
 * is installed, else state "connected". strength 0-100 with a recent quality
 * while registered, else -1. tech 5G/LTE/H+/H/3G/E/G/2G or "". Every trigger
 * re-reads everything (GetManagedObjects); bursts cost one read; re-read every
 * OMAMOBILE_CELL_WATCH_INTERVAL s (20) and 1, 3 and 10 s after the service
 * gets a new owner. It names no operator, number, IMEI or SIM. It exits when
 * stdout closes. Tests: OMAMOBILE_CELL_WATCH_TEST_UNIT=1 asks for the data
 * unit on the --session bus too (the Python never does there). */
#define _GNU_SOURCE
#include <systemd/sd-bus.h>
#include <systemd/sd-event.h>
#include "common.h"

#define MM "org.freedesktop.ModemManager1"
#define MM_PATH "/org/freedesktop/ModemManager1"
#define MODEM MM ".Modem"
#define MODEM3GPP MODEM ".Modem3gpp"
#define OM "org.freedesktop.DBus.ObjectManager"
#define PROPS "org.freedesktop.DBus.Properties"
#define SYSTEMD "org.freedesktop.systemd1"
#define DATA_UNIT "omamobile-sit-data.service"

static sd_bus *bus;
static sd_event *loop;
static sd_event_source *flush_src;
static int session_mode, test_unit;
static char *last_line, *unit_path;

static const char *state_name(int raw) {
	switch (raw) {
	case -1: return "failed";
	case 2: return "locked";
	case 3: case 4: return "off";
	case 8: case 9: case 10: return "registered";
	case 11: return "connected";
	default: return "searching";  /* 0, 1, 5, 6, 7 and anything else */
	}
}

static const char *tech_label(uint32_t bits) {
	static const struct { uint32_t mask; const char *label; } tech[] = {
		{1u << 15, "5G"}, {(1u << 14) | (1u << 16) | (1u << 17), "LTE"}, {1u << 9, "H+"},
		{(1u << 6) | (1u << 7) | (1u << 8), "H"}, {1u << 5, "3G"}, {1u << 4, "E"}, {1u << 3, "G"},
		{(1u << 1) | (1u << 2), "2G"},
	};
	for (size_t i = 0; i < sizeof tech / sizeof *tech; i++)
		if (bits & tech[i].mask) return tech[i].label;
	return "";
}

typedef struct {
	int found;
	int64_t state, failed_reason, access, reg_state;
	int64_t quality;
	int recent;
} modem_t;

/* An integer-ish variant's value (any D-Bus integer type or a boolean). */
static int read_int_variant(sd_bus_message *m, int64_t *out) {
	char type;
	const char *contents;
	int r = sd_bus_message_peek_type(m, &type, &contents);
	if (r < 0) return r;
	if (!contents || strlen(contents) != 1) return sd_bus_message_skip(m, "v");
	union { int32_t i; uint32_t u; int16_t n; uint16_t q; int64_t x; uint64_t t; uint8_t y; int b; } v;
	if ((r = sd_bus_message_enter_container(m, 'v', contents)) < 0) return r;
	switch (contents[0]) {
	case 'i': r = sd_bus_message_read_basic(m, 'i', &v.i); *out = v.i; break;
	case 'u': r = sd_bus_message_read_basic(m, 'u', &v.u); *out = v.u; break;
	case 'n': r = sd_bus_message_read_basic(m, 'n', &v.n); *out = v.n; break;
	case 'q': r = sd_bus_message_read_basic(m, 'q', &v.q); *out = v.q; break;
	case 'x': r = sd_bus_message_read_basic(m, 'x', &v.x); *out = v.x; break;
	case 't': r = sd_bus_message_read_basic(m, 't', &v.t); *out = (int64_t)v.t; break;
	case 'y': r = sd_bus_message_read_basic(m, 'y', &v.y); *out = v.y; break;
	case 'b': r = sd_bus_message_read_basic(m, 'b', &v.b); *out = v.b; break;
	default: r = sd_bus_message_skip(m, contents); break;
	}
	if (r < 0) return r;
	return sd_bus_message_exit_container(m);
}

/* One interface's a{sv}, taking the properties the bar needs. */
static int read_iface_props(sd_bus_message *m, modem_t *md, int gpp) {
	int r = sd_bus_message_enter_container(m, 'a', "{sv}");
	while (r >= 0 && (r = sd_bus_message_enter_container(m, 'e', "sv")) > 0) {
		const char *key;
		if ((r = sd_bus_message_read(m, "s", &key)) < 0) break;
		if (gpp && !strcmp(key, "RegistrationState")) r = read_int_variant(m, &md->reg_state);
		else if (!gpp && !strcmp(key, "State")) r = read_int_variant(m, &md->state);
		else if (!gpp && !strcmp(key, "StateFailedReason")) r = read_int_variant(m, &md->failed_reason);
		else if (!gpp && !strcmp(key, "AccessTechnologies")) r = read_int_variant(m, &md->access);
		else if (!gpp && !strcmp(key, "SignalQuality")) {
			const char *c;
			if ((r = sd_bus_message_peek_type(m, NULL, &c)) < 0) break;
			if (c && !strcmp(c, "(ub)")) {
				uint32_t q;
				int recent;
				if ((r = sd_bus_message_read(m, "v", "(ub)", &q, &recent)) >= 0) md->quality = q, md->recent = recent;
			} else r = sd_bus_message_skip(m, "v");
		} else r = sd_bus_message_skip(m, "v");
		if (r < 0) break;
		r = sd_bus_message_exit_container(m);
	}
	if (r < 0) return r;
	return sd_bus_message_exit_container(m);
}

static int has_owner(const char *name) {
	sd_bus_message *m = NULL;
	int yes = 0;
	if (sd_bus_call_method(bus, "org.freedesktop.DBus", "/org/freedesktop/DBus", "org.freedesktop.DBus",
			       "NameHasOwner", NULL, &m, "s", name) >= 0)
		sd_bus_message_read(m, "b", &yes);
	sd_bus_message_unref(m);
	return yes;
}

static int path_cmp(const void *a, const void *b) { return strcmp(*(char *const *)a, *(char *const *)b); }

/* The first modem (sorted object paths) with its 3GPP properties. Returns
 * <0 on a malformed reply (logged by the caller); no modem is md->found 0. */
static int first_modem(modem_t *md) {
	memset(md, 0, sizeof *md);
	if (!has_owner(MM)) return 0;
	sd_bus_message *m = NULL;
	if (sd_bus_call_method(bus, MM, MM_PATH, OM, "GetManagedObjects", NULL, &m, "") < 0) return 0;
	/* Pass 1: the paths with a Modem interface, sorted; pass 2 reads the first. */
	char **paths = NULL;
	size_t n = 0;
	int r = sd_bus_message_enter_container(m, 'a', "{oa{sa{sv}}}");
	while (r >= 0 && (r = sd_bus_message_enter_container(m, 'e', "oa{sa{sv}}")) > 0) {
		const char *path;
		if ((r = sd_bus_message_read(m, "o", &path)) < 0) break;
		int is_modem = 0;
		if ((r = sd_bus_message_enter_container(m, 'a', "{sa{sv}}")) < 0) break;
		while ((r = sd_bus_message_enter_container(m, 'e', "sa{sv}")) > 0) {
			const char *iface;
			if ((r = sd_bus_message_read(m, "s", &iface)) < 0) break;
			if (!strcmp(iface, MODEM)) is_modem = 1;
			if ((r = sd_bus_message_skip(m, "a{sv}")) < 0) break;
			if ((r = sd_bus_message_exit_container(m)) < 0) break;
		}
		if (r < 0) break;
		if ((r = sd_bus_message_exit_container(m)) < 0) break;
		if (is_modem) paths = realloc(paths, (n + 1) * sizeof *paths), paths[n++] = strdup(path);
		r = sd_bus_message_exit_container(m);
	}
	if (r >= 0 && n) {
		qsort(paths, n, sizeof *paths, path_cmp);
		r = sd_bus_message_rewind(m, 1);
		if (r >= 0) r = sd_bus_message_enter_container(m, 'a', "{oa{sa{sv}}}");
		while (r >= 0 && (r = sd_bus_message_enter_container(m, 'e', "oa{sa{sv}}")) > 0) {
			const char *path;
			if ((r = sd_bus_message_read(m, "o", &path)) < 0) break;
			if (strcmp(path, paths[0])) {
				if ((r = sd_bus_message_skip(m, "a{sa{sv}}")) < 0) break;
				r = sd_bus_message_exit_container(m);
				continue;
			}
			md->found = 1;
			if ((r = sd_bus_message_enter_container(m, 'a', "{sa{sv}}")) < 0) break;
			while ((r = sd_bus_message_enter_container(m, 'e', "sa{sv}")) > 0) {
				const char *iface;
				if ((r = sd_bus_message_read(m, "s", &iface)) < 0) break;
				if (!strcmp(iface, MODEM)) r = read_iface_props(m, md, 0);
				else if (!strcmp(iface, MODEM3GPP)) r = read_iface_props(m, md, 1);
				else r = sd_bus_message_skip(m, "a{sv}");
				if (r < 0) break;
				if ((r = sd_bus_message_exit_container(m)) < 0) break;
			}
			break;
		}
	}
	for (size_t i = 0; i < n; i++) free(paths[i]);
	free(paths);
	sd_bus_message_unref(m);
	return r < 0 ? r : 0;
}

static int on_reread(sd_bus_message *msg, void *u, sd_bus_error *e);

static int unit_prop(const char *prop, char **out) {
	return sd_bus_get_property_string(bus, SYSTEMD, unit_path, SYSTEMD ".Unit", prop, NULL, out);
}

/* 1/0 while omamobile-sit-data.service is installed, -1 where it isn't. */
static int data_unit_active(void) {
	if (!unit_path) {
		sd_bus_message *m = NULL;
		const char *p;
		if (sd_bus_call_method(bus, SYSTEMD, "/org/freedesktop/systemd1", SYSTEMD ".Manager", "LoadUnit",
				       NULL, &m, "s", DATA_UNIT) < 0 || sd_bus_message_read(m, "o", &p) < 0) {
			sd_bus_message_unref(m);
			return -1;
		}
		unit_path = strdup(p);
		sd_bus_message_unref(m);
		sd_bus_match_signal(bus, NULL, SYSTEMD, unit_path, PROPS, "PropertiesChanged", on_reread, NULL);
	}
	char *load = NULL, *active = NULL;
	int res = -1;
	if (unit_prop("LoadState", &load) >= 0 && !strcmp(load, "loaded") && unit_prop("ActiveState", &active) >= 0)
		res = !strcmp(active, "active") || !strcmp(active, "activating") || !strcmp(active, "reloading");
	free(load), free(active);
	return res;
}

static void emit(void) {
	modem_t md;
	if (first_modem(&md) < 0) {
		fprintf(stderr, "omamobile-cell-watch: read failed: malformed ModemManager reply\n");
		return;
	}
	buf_t b = {0};
	if (!md.found) {
		buf_str(&b, "{\"modem\":false,\"state\":\"none\",\"strength\":-1,\"tech\":\"\",\"roaming\":false}\n");
	} else {
		const char *state = state_name((int)md.state);
		if (md.state == -1 && (md.failed_reason == 2 || md.failed_reason == 3)) state = "no-sim";
		int registered = !strcmp(state, "registered") || !strcmp(state, "connected");
		int64_t q = md.quality < 0 ? 0 : md.quality > 100 ? 100 : md.quality;
		int roaming = registered && (md.reg_state == 5 || md.reg_state == 7 || md.reg_state == 10);
		int on = session_mode && !test_unit ? -1 : data_unit_active();
		int data = on < 0 ? !strcmp(state, "connected") : on;
		buf_printf(&b, "{\"modem\":true,\"state\":\"%s\",\"strength\":%lld,\"tech\":\"%s\",", state,
			   (long long)(md.recent && registered ? q : -1), registered ? tech_label((uint32_t)md.access) : "");
		buf_printf(&b, "\"roaming\":%s,\"data\":%s}\n", roaming ? "true" : "false", data ? "true" : "false");
	}
	if (last_line && !strcmp(last_line, b.s)) { free(b.s); return; }
	free(last_line);
	last_line = b.s;
	if (!put_line(b.s, b.n)) sd_event_exit(loop, 0);
}

/* A burst of signals costs one read. */
static int on_flush(sd_event_source *s, void *u) {
	(void)s, (void)u;
	emit();
	return 0;
}
static void reread(void) { sd_event_source_set_enabled(flush_src, SD_EVENT_ONESHOT); }
static int on_reread(sd_bus_message *msg, void *u, sd_bus_error *e) {
	(void)msg, (void)u, (void)e;
	reread();
	return 0;
}
static int on_later(sd_event_source *s, uint64_t usec, void *u) {
	(void)usec, (void)u;
	reread();
	sd_event_source_unref(s);
	return 0;
}
static void later(uint64_t ms) {
	uint64_t now;
	sd_event_source *s;  /* not floating: its callback drops it */
	sd_event_now(loop, CLOCK_MONOTONIC, &now);
	sd_event_add_time(loop, &s, CLOCK_MONOTONIC, now + ms * 1000, 0, on_later, NULL);
}

static int on_owner(sd_bus_message *msg, void *u, sd_bus_error *e) {
	const char *name, *old, *new_;
	(void)u, (void)e;
	reread();
	if (sd_bus_message_read(msg, "sss", &name, &old, &new_) >= 0 && new_ && *new_) {
		later(1000), later(3000), later(10000);
	}
	return 0;
}

static uint64_t interval_s = 20;
static int on_tick(sd_event_source *s, uint64_t usec, void *u) {
	(void)u;
	reread();
	sd_event_source_set_time(s, usec + interval_s * 1000000);
	return 0;
}

int main(int argc, char **argv) {
	for (int i = 1; i < argc; i++)
		if (!strcmp(argv[i], "--session")) session_mode = 1;
	test_unit = getenv("OMAMOBILE_CELL_WATCH_TEST_UNIT") != NULL;
	const char *iv = getenv("OMAMOBILE_CELL_WATCH_INTERVAL");
	if (iv) {
		char *end;
		long v = strtol(iv, &end, 10);
		if (end != iv && !*end) interval_s = v < 1 ? 1 : (uint64_t)v;
	}
	signal(SIGPIPE, SIG_IGN);
	if ((session_mode ? sd_bus_open_user(&bus) : sd_bus_open_system(&bus)) < 0 || sd_event_default(&loop) < 0) {
		fprintf(stderr, "omamobile-cell-watch: no D-Bus\n");
		return 1;
	}
	sd_bus_attach_event(bus, loop, 0);
	sd_event_add_defer(loop, &flush_src, on_flush, NULL);
	sd_event_source_set_enabled(flush_src, SD_EVENT_OFF);
	/* Any change on ModemManager's objects and any modem added or removed. */
	sd_bus_add_match(bus, NULL, "type='signal',sender='" MM "',interface='" PROPS "',member='PropertiesChanged'", on_reread, NULL);
	sd_bus_add_match(bus, NULL, "type='signal',sender='" MM "',interface='" OM "',member='InterfacesAdded'", on_reread, NULL);
	sd_bus_add_match(bus, NULL, "type='signal',sender='" MM "',interface='" OM "',member='InterfacesRemoved'", on_reread, NULL);
	sd_bus_add_match(bus, NULL,
			 "type='signal',sender='org.freedesktop.DBus',interface='org.freedesktop.DBus',"
			 "member='NameOwnerChanged',arg0='" MM "'", on_owner, NULL);
	uint64_t now;
	sd_event_now(loop, CLOCK_MONOTONIC, &now);
	sd_event_source *t;
	sd_event_add_time(loop, &t, CLOCK_MONOTONIC, now + interval_s * 1000000, 0, on_tick, NULL);
	sd_event_source_set_enabled(t, SD_EVENT_ON);
	quit_on_signals(loop);
	quit_on_stdout_close(loop);
	emit();
	sd_event_loop(loop);
	return 0;
}
