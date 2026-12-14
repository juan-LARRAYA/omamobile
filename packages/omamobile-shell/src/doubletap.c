/* SPDX-License-Identifier: MIT
 * omamobile-doubletap, native: the same behaviour as omamobile-shell's Python
 * helper (with a 2 s dark-idle DPMS poll), in well under 1 MB.
 *
 * Two short taps close together in time and place on the touchscreen of a
 * dark phone run `omamobile-keys double-tap`. Reads the first evdev node with
 * INPUT_PROP_DIRECT, BTN_TOUCH and ABS_MT_POSITION_X, without grabbing it.
 * When the screen goes from lit to dark it runs `omamobile-keys dark-unlocked`.
 * Proximity (iio-sensor-proxy, net.hadess.SensorProxy on the system bus,
 * never auto-started): the first touch on a dark screen claims it, a double
 * tap while near is ignored, and the claim ends after RELEASE_AFTER s of no
 * touches. Without the service or the sensor nothing changes.
 *
 * Tests: OMAMOBILE_DOUBLETAP_DEVICE=path (an event stream instead of the
 * search), OMAMOBILE_DOUBLETAP_SYSFS=root (instead of /sys),
 * OMAMOBILE_DOUBLETAP_BUS=session (the sensor proxy on the session bus);
 * `omamobile-doubletap --feed` reads "t type code value" lines on stdin and
 * prints the line numbers where a double tap completes (the gesture alone). */
#define _GNU_SOURCE
#include <dirent.h>
#include <glob.h>
#include <linux/input.h>
#include <sys/ioctl.h>
#include <systemd/sd-bus.h>
#include "common.h"

#define TAP_MAX 0.30
#define GAP_MAX 0.40
#define DIST_MAX 0.14
#define WAIT_S 5
#define FRESH 0.3
#define RELEASE_AFTER 2.0
#define DBUS_TIMEOUT_US 200000
#define DARK_POLL 0.25
#define DARK_IDLE_POLL 2.0

static const char *sysfs = "/sys";

/* ----------------------------------------------------------- gesture */

typedef struct {
	double dist_max;
	int x, y, down, have_last;
	double down_at, last_at;
	int down_x, down_y, last_x, last_y;
} taps_t;

static int taps_feed(taps_t *d, double t, int type, int code, int value) {
	if (type == EV_ABS && code == ABS_MT_POSITION_X) d->x = value;
	else if (type == EV_ABS && code == ABS_MT_POSITION_Y) d->y = value;
	else if (type == EV_KEY && code == BTN_TOUCH) {
		if (value == 1) {
			d->down = 1, d->down_at = t, d->down_x = d->x, d->down_y = d->y;
		} else if (d->down) {
			double down_at = d->down_at;
			d->down = 0;
			if (t - down_at > TAP_MAX) { d->have_last = 0; return 0; }
			int had = d->have_last;
			double last_at = d->last_at;
			int lx = d->last_x, ly = d->last_y;
			d->have_last = 1, d->last_at = t, d->last_x = d->down_x, d->last_y = d->down_y;
			if (had && down_at - last_at <= GAP_MAX &&
			    abs(d->down_x - lx) + abs(d->down_y - ly) <= d->dist_max) {
				d->have_last = 0;
				return 1;
			}
		}
	}
	return 0;
}

/* --------------------------------------------------------------- sysfs */

static int read_line(const char *path, char *out, size_t n) {
	FILE *f = fopen(path, "r");
	if (!f) return -1;
	if (!fgets(out, (int)n, f)) out[0] = 0;
	fclose(f);
	out[strcspn(out, "\n")] = 0;
	return 0;
}

/* Bit `bit` of a sysfs capability mask (hex words, most significant first). */
static int mask_has(const char *text, int bit) {
	unsigned long long words[64];
	int n = 0;
	const char *p = text;
	while (*p && n < 64) {
		while (*p == ' ') p++;
		if (!*p) break;
		char *end;
		words[n++] = strtoull(p, &end, 16);
		if (end == p) return 0;
		p = end;
	}
	int w = bit / 64;
	if (w >= n) return 0;
	return (int)(words[n - 1 - w] >> (bit % 64) & 1);
}

static int event_number(const char *name) { return atoi(name + 5); }
static int by_number(const struct dirent **a, const struct dirent **b) {
	return event_number((*a)->d_name) - event_number((*b)->d_name);
}
static int is_event(const struct dirent *d) { return !strncmp(d->d_name, "event", 5); }

static int find_touchscreen(char *out, size_t n) {
	const char *forced = getenv("OMAMOBILE_DOUBLETAP_DEVICE");
	if (forced && *forced) { snprintf(out, n, "%s", forced); return 1; }
	char dir[512];
	snprintf(dir, sizeof dir, "%s/class/input", sysfs);
	struct dirent **list;
	int count = scandir(dir, &list, is_event, by_number), found = 0;
	for (int i = 0; i < count; i++) {
		char path[1024], props[1024], keys[1024], abss[1024];
		const char *e = list[i]->d_name;
		snprintf(path, sizeof path, "%s/%s/device/properties", dir, e);
		if (!found && read_line(path, props, sizeof props) == 0) {
			snprintf(path, sizeof path, "%s/%s/device/capabilities/key", dir, e);
			if (read_line(path, keys, sizeof keys) == 0) {
				snprintf(path, sizeof path, "%s/%s/device/capabilities/abs", dir, e);
				if (read_line(path, abss, sizeof abss) == 0 && mask_has(props, INPUT_PROP_DIRECT) &&
				    mask_has(keys, BTN_TOUCH) && mask_has(abss, ABS_MT_POSITION_X)) {
					snprintf(out, n, "/dev/input/%s", e);
					found = 1;
				}
			}
		}
		free(list[i]);
	}
	if (count > 0) free(list);
	return found;
}

static int x_range(int fd) {
	struct input_absinfo a;
	if (ioctl(fd, EVIOCGABS(ABS_MT_POSITION_X), &a) < 0) return 1080;
	return a.maximum > a.minimum ? a.maximum - a.minimum : 1080;
}

static int dsi_states(int *dark) {
	char pat[512];
	glob_t g;
	snprintf(pat, sizeof pat, "%s/class/drm/*-DSI-*/dpms", sysfs);
	int found = 0;
	*dark = 0;
	if (glob(pat, 0, NULL, &g) == 0) {
		for (size_t i = 0; i < g.gl_pathc; i++) {
			char s[64];
			if (read_line(g.gl_pathv[i], s, sizeof s) < 0) continue;
			found++;
			if (strcmp(s, "On")) *dark = 1;
		}
		globfree(&g);
	}
	return found;
}

/* The panel is off; with no DSI connector it can't tell and says dark. */
static int screen_dark(void) {
	int dark;
	return dsi_states(&dark) == 0 || dark;
}

static int has_dsi(void) {
	char pat[512];
	glob_t g;
	snprintf(pat, sizeof pat, "%s/class/drm/*-DSI-*/dpms", sysfs);
	int r = glob(pat, 0, NULL, &g), found = r == 0 && g.gl_pathc > 0;
	if (r == 0) globfree(&g);
	return found;
}

/* ----------------------------------------------------------- proximity */

#define PROX_NAME "net.hadess.SensorProxy"
#define PROX_PATH "/net/hadess/SensorProxy"

static sd_bus *pbus;
static int claimed;
static double claimed_at;

static int prox_call(const char *iface, const char *method, const char *prop, int *out) {
	sd_bus_message *m = NULL, *reply = NULL;
	int r;
	if (!pbus) {
		const char *which = getenv("OMAMOBILE_DOUBLETAP_BUS");
		r = which && !strcmp(which, "session") ? sd_bus_open_user(&pbus) : sd_bus_open_system(&pbus);
		if (r < 0) { pbus = NULL; return r; }
	}
	r = sd_bus_message_new_method_call(pbus, &m, PROX_NAME, PROX_PATH, iface, method);
	if (r >= 0) r = sd_bus_message_set_auto_start(m, 0);  /* never start a sensor service */
	if (r >= 0 && prop) r = sd_bus_message_append(m, "ss", PROX_NAME, prop);
	if (r >= 0) r = sd_bus_call(pbus, m, DBUS_TIMEOUT_US, NULL, &reply);
	if (r >= 0 && out) r = sd_bus_message_read(reply, "v", "b", out);
	sd_bus_message_unref(m);
	sd_bus_message_unref(reply);
	return r;
}

static void prox_claim(void) {
	int has = 0;
	if (claimed) return;
	if (prox_call("org.freedesktop.DBus.Properties", "Get", "HasProximity", &has) >= 0 && has &&
	    prox_call(PROX_NAME, "ClaimProximity", NULL, NULL) >= 0)
		claimed = 1, claimed_at = mono_now();
}

static int prox_near(void) {
	int near = 0;
	if (!claimed) return 0;
	double left = FRESH - (mono_now() - claimed_at);
	if (left > 0) {
		struct timespec ts = {(time_t)left, (long)((left - (time_t)left) * 1e9)};
		nanosleep(&ts, NULL);
	}
	if (prox_call("org.freedesktop.DBus.Properties", "Get", "ProximityNear", &near) < 0) return 0;
	return near;
}

static void prox_release(void) {
	if (!claimed) return;
	claimed = 0;
	prox_call(PROX_NAME, "ReleaseProximity", NULL, NULL);
}

/* --------------------------------------------------------------- watch */

static void keys(const char *what) {
	char *argv[] = {"omamobile-keys", (char *)what, NULL};
	run_wait(argv);
}

static char said[2400];
static void say(const char *text) {
	if (!strcmp(text, said)) return;  /* once per change, not every WAIT s */
	snprintf(said, sizeof said, "%s", text);
	printf("omamobile-doubletap: %s\n", text);
	fflush(stdout);
}

/* Returns 0 at end of stream, -errno on a read error. */
static int watch(int fd) {
	taps_t taps = {.dist_max = DIST_MAX * x_range(fd)};
	double last_touch = 0;
	int can_tell = has_dsi();
	int was_dark = can_tell ? screen_dark() : 0, rc = 0;
	struct input_event ev[64];
	for (;;) {
		if (can_tell) {
			int dark = screen_dark();
			if (dark && !was_dark) keys("dark-unlocked");
			was_dark = dark;
		}
		struct pollfd p = {fd, POLLIN, 0};
		int n = poll(&p, 1, (int)((was_dark ? DARK_IDLE_POLL : DARK_POLL) * 1000));
		if (n < 0 && errno == EINTR) continue;
		if (n == 0) {
			if (claimed && mono_now() - last_touch >= RELEASE_AFTER) prox_release();
			continue;
		}
		ssize_t got = read(fd, ev, sizeof ev);
		if (got < 0) {
			if (errno == EINTR || errno == EAGAIN) continue;
			rc = -errno;
			break;
		}
		if (got == 0) break;
		for (size_t i = 0; i < (size_t)got / sizeof *ev; i++) {
			struct input_event *e = &ev[i];
			if (e->type == EV_KEY && e->code == BTN_TOUCH && e->value == 1) {
				last_touch = mono_now();
				if (!claimed && screen_dark()) prox_claim();
			}
			double t = e->input_event_sec + e->input_event_usec / 1e6;
			if (taps_feed(&taps, t, e->type, e->code, e->value)) {
				if (prox_near()) {
					printf("omamobile-doubletap: proximity near, double tap ignored\n");
					fflush(stdout);
				} else keys("double-tap");
			}
		}
	}
	prox_release();
	close(fd);
	return rc;
}

static int feed_mode(void) {
	taps_t taps = {.dist_max = DIST_MAX * 1080};
	char line[256];
	long n = 0;
	while (fgets(line, sizeof line, stdin)) {
		double t;
		int type, code, value;
		n++;
		if (sscanf(line, "%lf %d %d %d", &t, &type, &code, &value) == 4 && taps_feed(&taps, t, type, code, value))
			printf("%ld\n", n);
	}
	return 0;
}

int main(int argc, char **argv) {
	if (argc > 1 && !strcmp(argv[1], "--feed")) return feed_mode();
	const char *s = getenv("OMAMOBILE_DOUBLETAP_SYSFS");
	if (s && *s) sysfs = s;
	signal(SIGPIPE, SIG_IGN);
	for (;;) {
		char path[1024], msg[2400];
		if (!find_touchscreen(path, sizeof path)) {
			say("no touchscreen yet");
			sleep(WAIT_S);
			continue;
		}
		int fd = open(path, O_RDONLY | O_CLOEXEC);
		if (fd < 0) {
			snprintf(msg, sizeof msg, "%s: [Errno %d] %s: '%s'", path, errno, strerror(errno), path);
			say(msg);
			sleep(WAIT_S);
			continue;
		}
		snprintf(msg, sizeof msg, "watching %s", path);
		say(msg);
		int rc = watch(fd);
		if (rc < 0) {
			snprintf(msg, sizeof msg, "%s: [Errno %d] %s", path, -rc, strerror(-rc));
			say(msg);
		}
		sleep(WAIT_S);
	}
}
