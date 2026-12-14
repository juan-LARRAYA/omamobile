/* SPDX-License-Identifier: MIT
 * omamobile-call-watch, native: the same contract as the Python helper of
 * omamobile-shell (/usr/bin/omamobile-call-watch), in ~1 MB instead of ~17.
 *
 * Follows omatel's agent (org.omamobile.Phone1 on the session bus) and prints
 * its whole state as one JSON line whenever it changes:
 *   {"agent":true,"calls":[{"id":..,"number":..,"name":..,"direction":..,
 *    "state":..,"startedMs":..,"answeredMs":..,"silenced":..}],"muted":false,
 *    "route":"earpiece","audioRouting":false,"replies":[..]}
 * A ringing call that isn't silenced lights the screen (omarchy-shell lock
 * wake, else omarchy-brightness-display on) unless --no-wake. It owns
 * org.omamobile.CallCard and holds a logind sleep inhibitor (block) while a
 * call rings or runs. --observe only reports: no wake, no name, no inhibitor.
 * OMAMOBILE_CALL_WATCH_HOLD_LOG=file writes "hold"/"release" there instead
 * of asking logind (tests). Numbers and names go to stdout only. It exits
 * when stdout closes. */
#define _GNU_SOURCE
#include <ctype.h>
#include <systemd/sd-bus.h>
#include <systemd/sd-event.h>
#include "common.h"

#define PHONE "org.omamobile.Phone1"
#define PHONE_PATH "/org/omamobile/Phone1"
#define PROPS "org.freedesktop.DBus.Properties"
#define CARD_NAME "org.omamobile.CallCard"
#define MAX_REPLIES 6

static const char *DEFAULT_REPLIES[] = {
	"Can't talk now. Call you later?", "I'll call you back.", "I'm on my way.",
	"Can you text me instead?", NULL,
};

static sd_bus *bus;
static sd_event *loop;
static int observe, do_wake = 1;
static char *last_line;
static const char *hold_log;
static int hold_fd = -1;

/* ------------------------------------------------- quick replies (TOML) */

static const char *skip_ws(const char *p, int newlines) {
	for (;;) {
		while (*p == ' ' || *p == '\t' || (newlines && (*p == '\n' || *p == '\r'))) p++;
		if (newlines && *p == '#') { while (*p && *p != '\n') p++; continue; }
		return p;
	}
}

static void put_utf8(buf_t *b, uint32_t c) {
	char t[4];
	if (c < 0x80) t[0] = c, buf_add(b, t, 1);
	else if (c < 0x800) t[0] = 0xC0 | c >> 6, t[1] = 0x80 | (c & 63), buf_add(b, t, 2);
	else if (c < 0x10000) t[0] = 0xE0 | c >> 12, t[1] = 0x80 | (c >> 6 & 63), t[2] = 0x80 | (c & 63), buf_add(b, t, 3);
	else t[0] = 0xF0 | c >> 18, t[1] = 0x80 | (c >> 12 & 63), t[2] = 0x80 | (c >> 6 & 63), t[3] = 0x80 | (c & 63), buf_add(b, t, 4);
}

/* One TOML basic ("...") or literal ('...') string at *pp into out; 0 on a
 * malformed one. */
static int toml_string(const char **pp, buf_t *out) {
	const char *p = *pp;
	char q = *p++;
	if (p[0] == q && p[1] == q) return 0;  /* multi-line strings: not here */
	while (*p && *p != q && *p != '\n') {
		if (q == '"' && *p == '\\') {
			p++;
			char e = *p++;
			const char *m = strchr("btnfr\"\\", e);
			if (m && e) { char c = "\b\t\n\f\r\"\\"[m - "btnfr\"\\"]; buf_add(out, &c, 1); continue; }
			if (e == 'u' || e == 'U') {
				int n = e == 'u' ? 4 : 8;
				uint32_t c = 0;
				for (int i = 0; i < n; i++, p++) {
					if (!isxdigit((unsigned char)*p)) return 0;
					c = c * 16 + (isdigit((unsigned char)*p) ? *p - '0' : (tolower((unsigned char)*p) - 'a' + 10));
				}
				put_utf8(out, c);
				continue;
			}
			return 0;
		}
		buf_add(out, p++, 1);
	}
	if (*p != q) return 0;
	*pp = p + 1;
	return 1;
}

/* omatel's quick_replies from ~/.config/omatel/settings.toml (a top-level
 * array): the non-blank strings, at most six; the defaults when the file or
 * the key is missing, or the key isn't an array. */
static int quick_replies(buf_t *out) {
	const char *cfg = getenv("XDG_CONFIG_HOME");
	char path[4096];
	if (cfg && *cfg) snprintf(path, sizeof path, "%s/omatel/settings.toml", cfg);
	else snprintf(path, sizeof path, "%s/.config/omatel/settings.toml", getenv("HOME") ? getenv("HOME") : "");
	buf_t file = {0}, s = {0};
	int n = 0, ok = 0;
	FILE *f = fopen(path, "r");
	if (f) {
		char chunk[4096];
		size_t r;
		while ((r = fread(chunk, 1, sizeof chunk, f)) > 0 && file.n < (1 << 20)) buf_add(&file, chunk, r);
		fclose(f);
	}
	const char *p = file.s;
	while (p && *p) {
		const char *line = skip_ws(p, 0);
		if (*line == '[') break;  /* a table: what follows isn't top level */
		if (!strncmp(line, "quick_replies", 13)) {
			const char *v = skip_ws(line + 13, 0);
			if (*v == '=') {
				v = skip_ws(v + 1, 0);
				if (*v != '[') break;  /* not an array: defaults */
				v++;
				buf_t items = {0};
				int count = 0;
				for (;;) {
					v = skip_ws(v, 1);
					if (*v == ']') { ok = 1; break; }
					if (*v == '"' || *v == '\'') {
						buf_reset(&s);
						if (!toml_string(&v, &s)) break;
						const char *a = s.s ? s.s : "";
						while (*a && isspace((unsigned char)*a)) a++;
						if (*a && count < MAX_REPLIES) {
							if (count++) buf_add(&items, ",", 1);
							buf_json_str(&items, s.s);
						}
					} else {  /* another type: not a string, skipped */
						while (*v && *v != ',' && *v != ']' && *v != '\n') v++;
					}
					v = skip_ws(v, 1);
					if (*v == ',') { v++; continue; }
					if (*v == ']') { ok = 1; break; }
					break;
				}
				if (ok) { buf_add(out, "[", 1); if (items.s) buf_str(out, items.s); buf_add(out, "]", 1); n = 1; }
				free(items.s);
				break;
			}
		}
		const char *nl = strchr(p, '\n');
		p = nl ? nl + 1 : NULL;
	}
	free(file.s), free(s.s);
	if (!n) {
		buf_add(out, "[", 1);
		for (int i = 0; DEFAULT_REPLIES[i]; i++) {
			if (i) buf_add(out, ",", 1);
			buf_json_str(out, DEFAULT_REPLIES[i]);
		}
		buf_add(out, "]", 1);
	}
	return n;
}

/* --------------------------------------------------------- sleep hold */

static void note(const char *word) {
	FILE *f = fopen(hold_log, "a");
	if (f) fprintf(f, "%s\n", word), fclose(f);
}

static int logind_inhibit(void) {
	sd_bus *sys = NULL;
	sd_bus_message *reply = NULL;
	sd_bus_error err = SD_BUS_ERROR_NULL;
	int fd = -1, in;
	if (sd_bus_open_system(&sys) < 0) return -1;
	if (sd_bus_call_method(sys, "org.freedesktop.login1", "/org/freedesktop/login1",
			       "org.freedesktop.login1.Manager", "Inhibit", &err, &reply, "ssss",
			       "sleep", "Omamobile calls", "A call is ringing or in progress", "block") >= 0 &&
	    sd_bus_message_read(reply, "h", &in) >= 0)
		fd = fcntl(in, F_DUPFD_CLOEXEC, 3);
	sd_bus_error_free(&err);
	sd_bus_message_unref(reply);
	sd_bus_flush_close_unref(sys);
	return fd;
}

/* Held while want; a failure leaves the phone unheld, tried at the next update. */
static void hold_update(int want) {
	if (observe) return;
	if (want && hold_fd < 0) {
		if (hold_log) note("hold"), hold_fd = 1000000;
		else hold_fd = logind_inhibit();
	} else if (!want && hold_fd >= 0) {
		if (hold_log) note("release");
		else close(hold_fd);
		hold_fd = -1;
	}
}

/* --------------------------------------------------------------- wake */

static void wake(void) {
	char out[64];
	char *lock[] = {"omarchy-shell", "lock", "wake", NULL};
	char *bright[] = {"omarchy-brightness-display", "on", NULL};
	if (run_cmd(lock, 5, out, sizeof out) < 0) out[0] = 0;
	char *a = out, *e = out + strlen(out);
	while (*a && isspace((unsigned char)*a)) a++;
	while (e > a && isspace((unsigned char)e[-1])) *--e = 0;
	if (strcmp(a, "ok")) run_cmd(bright, 5, NULL, 0);
}

/* --------------------------------------------------------------- state */

typedef struct { char *f[5]; int64_t started, answered; } call_t;

static int read_calls(call_t **calls, size_t *n) {
	sd_bus_message *m = NULL;
	sd_bus_error err = SD_BUS_ERROR_NULL;
	int r = sd_bus_call_method(bus, PHONE, PHONE_PATH, PHONE, "ListCalls", &err, &m, "");
	sd_bus_error_free(&err);
	if (r < 0) return r;
	r = sd_bus_message_enter_container(m, 'a', "(sssssxx)");
	while (r >= 0 && (r = sd_bus_message_enter_container(m, 'r', "sssssxx")) > 0) {
		const char *s[5];
		int64_t a, b;
		if ((r = sd_bus_message_read(m, "sssssxx", &s[0], &s[1], &s[2], &s[3], &s[4], &a, &b)) < 0) break;
		*calls = realloc(*calls, (*n + 1) * sizeof **calls);
		call_t *c = &(*calls)[(*n)++];
		for (int i = 0; i < 5; i++) c->f[i] = strdup(s[i]);
		c->started = a, c->answered = b;
		r = sd_bus_message_exit_container(m);
	}
	sd_bus_message_unref(m);
	return r < 0 ? r : 0;
}

typedef struct { int muted, routing; char *route; char **silenced; } props_t;

static int read_props(props_t *p) {
	sd_bus_message *m = NULL;
	sd_bus_error err = SD_BUS_ERROR_NULL;
	int r = sd_bus_call_method(bus, PHONE, PHONE_PATH, PROPS, "GetAll", &err, &m, "s", PHONE);
	sd_bus_error_free(&err);
	if (r < 0) return r;
	r = sd_bus_message_enter_container(m, 'a', "{sv}");
	while (r >= 0 && (r = sd_bus_message_enter_container(m, 'e', "sv")) > 0) {
		const char *key, *sig;
		if ((r = sd_bus_message_read(m, "s", &key)) < 0) break;
		if ((r = sd_bus_message_peek_type(m, NULL, &sig)) < 0) break;
		if (!strcmp(key, "Muted") && !strcmp(sig, "b")) r = sd_bus_message_read(m, "v", "b", &p->muted);
		else if (!strcmp(key, "AudioRouting") && !strcmp(sig, "b")) r = sd_bus_message_read(m, "v", "b", &p->routing);
		else if (!strcmp(key, "Route") && !strcmp(sig, "s")) {
			const char *s;
			if ((r = sd_bus_message_read(m, "v", "s", &s)) >= 0) free(p->route), p->route = strdup(s);
		} else if (!strcmp(key, "SilencedCalls") && !strcmp(sig, "as")) {
			if ((r = sd_bus_message_enter_container(m, 'v', "as")) >= 0) {
				r = sd_bus_message_read_strv(m, &p->silenced);
				if (r >= 0) r = sd_bus_message_exit_container(m);
			}
		} else r = sd_bus_message_skip(m, "v");
		if (r < 0) break;
		r = sd_bus_message_exit_container(m);
	}
	sd_bus_message_unref(m);
	return r < 0 ? r : 0;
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

/* Report the agent's state (written only when it changed). *ringing says
 * whether a call rings unsilenced. Returns 0, or -1 when stdout is gone. */
static int emit(int *ringing) {
	call_t *calls = NULL;
	size_t n = 0;
	props_t p = {0};
	int agent = has_owner(PHONE);
	if (agent && (read_calls(&calls, &n) < 0 || read_props(&p) < 0)) {
		agent = 0;
	}
	buf_t b = {0};
	buf_printf(&b, "{\"agent\":%s,\"calls\":[", agent ? "true" : "false");
	if (ringing) *ringing = 0;
	for (size_t i = 0; agent && i < n; i++) {
		call_t *c = &calls[i];
		int silenced = 0;
		for (char **s = p.silenced; s && *s; s++) if (!strcmp(*s, c->f[0])) silenced = 1;
		if (i) buf_add(&b, ",", 1);
		static const char *keys[] = {"id", "number", "name", "direction", "state"};
		for (int k = 0; k < 5; k++) {
			buf_printf(&b, "%s\"%s\":", k ? "," : "{", keys[k]);
			buf_json_str(&b, c->f[k]);
		}
		buf_printf(&b, ",\"startedMs\":%lld,\"answeredMs\":%lld,\"silenced\":%s}",
			   (long long)c->started, (long long)c->answered, silenced ? "true" : "false");
		if (ringing && !silenced && (!strcmp(c->f[4], "ringing-in") || !strcmp(c->f[4], "waiting"))) *ringing = 1;
	}
	buf_printf(&b, "],\"muted\":%s,\"route\":", agent && p.muted ? "true" : "false");
	buf_json_str(&b, agent && p.route && *p.route ? p.route : "earpiece");
	buf_printf(&b, ",\"audioRouting\":%s,\"replies\":", agent && p.routing ? "true" : "false");
	quick_replies(&b);
	buf_add(&b, "}\n", 2);
	hold_update(agent && n > 0);
	for (size_t i = 0; i < n; i++) for (int k = 0; k < 5; k++) free(calls[i].f[k]);
	free(calls), free(p.route);
	for (char **s = p.silenced; s && *s; s++) free(*s);
	free(p.silenced);
	int rc = 0;
	if (!last_line || strcmp(last_line, b.s)) {
		if (!put_line(b.s, b.n)) rc = -1;
		free(last_line);
		last_line = b.s;
	} else free(b.s);
	if (rc < 0) sd_event_exit(loop, 0);
	return rc;
}

static int on_incoming(sd_bus_message *m, void *u, sd_bus_error *e) {
	int ringing;
	(void)m, (void)u, (void)e;
	if (emit(&ringing) == 0 && do_wake && ringing) wake();
	return 0;
}

static int on_change(sd_bus_message *m, void *u, sd_bus_error *e) {
	(void)m, (void)u, (void)e;
	emit(NULL);
	return 0;
}

static int on_timer(sd_event_source *s, uint64_t usec, void *u) {
	(void)u;
	emit(NULL);
	sd_event_source_set_time(s, usec + 30ULL * 1000000);
	return 0;
}

int main(int argc, char **argv) {
	for (int i = 1; i < argc; i++) {
		if (!strcmp(argv[i], "--observe")) observe = 1;
		else if (!strcmp(argv[i], "--no-wake")) do_wake = 0;
	}
	if (observe) do_wake = 0;
	signal(SIGPIPE, SIG_IGN);
	if (sd_bus_open_user(&bus) < 0 || sd_event_default(&loop) < 0) {
		fprintf(stderr, "omamobile-call-watch: no session bus\n");
		return 1;
	}
	sd_bus_attach_event(bus, loop, 0);
	if (!observe) {
		hold_log = getenv("OMAMOBILE_CALL_WATCH_HOLD_LOG");
		if (hold_log && !*hold_log) hold_log = NULL;
		/* Held for life; another card holding it already still gets reports. */
		sd_bus_request_name(bus, CARD_NAME, 0);
	}
	sd_bus_match_signal(bus, NULL, NULL, PHONE_PATH, PHONE, "IncomingCall", on_incoming, NULL);
	sd_bus_match_signal(bus, NULL, NULL, PHONE_PATH, PHONE, "CallStateChanged", on_change, NULL);
	sd_bus_match_signal(bus, NULL, NULL, PHONE_PATH, PROPS, "PropertiesChanged", on_change, NULL);
	sd_bus_add_match(bus, NULL,
			 "type='signal',sender='org.freedesktop.DBus',interface='org.freedesktop.DBus',"
			 "member='NameOwnerChanged',arg0='" PHONE "'", on_change, NULL);
	uint64_t now;
	sd_event_now(loop, CLOCK_MONOTONIC, &now);
	sd_event_source *t;
	sd_event_add_time(loop, &t, CLOCK_MONOTONIC, now + 30ULL * 1000000, 0, on_timer, NULL);
	sd_event_source_set_enabled(t, SD_EVENT_ON);
	quit_on_signals(loop);
	quit_on_stdout_close(loop);
	if (emit(NULL) < 0) return 0;
	sd_event_loop(loop);
	hold_update(0);
	return 0;
}
