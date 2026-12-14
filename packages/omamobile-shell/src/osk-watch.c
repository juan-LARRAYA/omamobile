/* SPDX-License-Identifier: MIT
 * omamobile-osk-watch: native C replacement for /usr/bin/omamobile-osk-watch
 * (squeekboard's sm.puri.OSK0 Visible property on the session bus).
 *
 * The shell launches up to three copies (omamobile.keyboard, omamobile.launcher,
 * omamobile.fingerprint). Replacing bash + gdbus (~1.3 MB, 2 procs each) with
 * one sd-bus binary (~0.25 MB, 1 proc each) cuts ~3 MB and 3-4 processes with
 * byte-for-byte identical output:
 *     visible true
 *     visible false
 * Starts with the current state (false if squeekboard is absent), tracks
 * PropertiesChanged and NameOwnerChanged, and exits cleanly when stdout closes
 * or on SIGTERM/SIGINT/SIGHUP.
 */
#define _GNU_SOURCE
#include <systemd/sd-bus.h>
#include <systemd/sd-event.h>
#include "common.h"

#define OSK_DEST "sm.puri.OSK0"
#define OSK_PATH "/sm/puri/OSK0"
#define OSK_IFACE "sm.puri.OSK0"

static sd_bus *g_bus;
static sd_event *g_ev;
static int g_last = -1; /* -1 unset, 0 false, 1 true */

static void report(int visible) {
	visible = visible ? 1 : 0;
	if (visible == g_last) return;
	g_last = visible;
	const char *line = visible ? "visible true\n" : "visible false\n";
	if (!put_line(line, strlen(line)))
		sd_event_exit(g_ev, 0);
}

static void query_visible(void) {
	sd_bus_message *reply = NULL;
	sd_bus_error err = SD_BUS_ERROR_NULL;
	int r = sd_bus_call_method(g_bus, OSK_DEST, OSK_PATH,
		"org.freedesktop.DBus.Properties", "Get",
		&err, &reply, "ss", OSK_IFACE, "Visible");
	int vis = 0;
	if (r >= 0) {
		if (sd_bus_message_enter_container(reply, 'v', "b") >= 0) {
			int b = 0;
			if (sd_bus_message_read(reply, "b", &b) > 0) vis = b ? 1 : 0;
			sd_bus_message_exit_container(reply);
		}
	}
	sd_bus_error_free(&err);
	sd_bus_message_unref(reply);
	report(vis);
}

static int on_props_changed(sd_bus_message *m, void *userdata, sd_bus_error *err) {
	(void)userdata; (void)err;
	const char *iface = NULL;
	if (sd_bus_message_read(m, "s", &iface) < 0 || !iface || strcmp(iface, OSK_IFACE) != 0)
		return 0;
	if (sd_bus_message_enter_container(m, 'a', "{sv}") < 0)
		return 0;
	int found = 0, vis = 0;
	while (sd_bus_message_enter_container(m, 'e', "sv") > 0) {
		const char *key = NULL;
		if (sd_bus_message_read(m, "s", &key) >= 0 && key && strcmp(key, "Visible") == 0) {
			if (sd_bus_message_enter_container(m, 'v', "b") >= 0) {
				int b = 0;
				if (sd_bus_message_read(m, "b", &b) > 0) {
					vis = b ? 1 : 0;
					found = 1;
				}
				sd_bus_message_exit_container(m);
			} else {
				sd_bus_message_skip(m, "v");
			}
		} else {
			sd_bus_message_skip(m, "v");
		}
		sd_bus_message_exit_container(m);
	}
	sd_bus_message_exit_container(m);
	if (found) {
		report(vis);
		return 0;
	}
	/* Check invalidated_properties in case Visible was invalidated without value. */
	if (sd_bus_message_enter_container(m, 'a', "s") >= 0) {
		const char *inv = NULL;
		while (sd_bus_message_read(m, "s", &inv) > 0) {
			if (inv && strcmp(inv, "Visible") == 0) {
				query_visible();
				break;
			}
		}
		sd_bus_message_exit_container(m);
	}
	return 0;
}

static int on_name_owner(sd_bus_message *m, void *userdata, sd_bus_error *err) {
	(void)userdata; (void)err;
	const char *name = NULL, *old_o = NULL, *new_o = NULL;
	if (sd_bus_message_read(m, "sss", &name, &old_o, &new_o) < 0) return 0;
	if (!name || strcmp(name, OSK_DEST) != 0) return 0;
	if (new_o && *new_o) query_visible();
	else report(0);
	return 0;
}

int main(void) {
	signal(SIGPIPE, SIG_IGN);
	if (sd_event_default(&g_ev) < 0) return 1;
	quit_on_signals(g_ev);
	if (sd_bus_open_user(&g_bus) < 0) return 1;
	if (sd_bus_attach_event(g_bus, g_ev, 0) < 0) return 1;

	quit_on_stdout_close(g_ev);

	sd_bus_match_signal(g_bus, NULL, OSK_DEST, OSK_PATH,
		"org.freedesktop.DBus.Properties", "PropertiesChanged", on_props_changed, NULL);
	sd_bus_match_signal(g_bus, NULL, "org.freedesktop.DBus", "/org/freedesktop/DBus",
		"org.freedesktop.DBus", "NameOwnerChanged", on_name_owner, NULL);

	query_visible();
	sd_event_loop(g_ev);

	sd_bus_flush_close_unref(g_bus);
	sd_event_unref(g_ev);
	return 0;
}
