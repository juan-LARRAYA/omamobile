// SPDX-License-Identifier: MIT
#define _GNU_SOURCE
#include <ctype.h>
#include <dirent.h>
#include <errno.h>
#include <fcntl.h>
#include <limits.h>
#if __has_include(<linux/magic.h>)
#include <linux/magic.h>
#else /* host replay on a system without kernel headers */
#define SELINUX_MAGIC 0xf97cff8c
#define EROFS_SUPER_MAGIC_V1 0xE0F5E1E2
#endif
#include <sched.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <strings.h>
#include <sys/socket.h>
#include <sys/stat.h>
#include <sys/statvfs.h>
#if __has_include(<sys/sysmacros.h>)
#include <sys/sysmacros.h>
#else /* BSD: major/minor come from sys/types.h */
#ifndef major
#define major(dev) ((int)(((dev) >> 24) & 0xff))
#define minor(dev) ((int)((dev) & 0xffffff))
#endif
#endif
#include <sys/time.h>
#include <sys/un.h>
#include <sys/wait.h>
#if __has_include(<sys/vfs.h>)
#include <sys/vfs.h>
#else /* BSD statfs has no f_type; these checks only matter on the phone */
#include <sys/mount.h>
#endif
#include <sys/xattr.h>
#include <time.h>
#include <unistd.h>

#ifndef CLONE_NEWNS
#define CLONE_NEWNS 0x00020000
#endif
#if !defined(__linux__)
#ifndef TRACE_REPLAY
#error Non-Linux builds support host replay only
#endif
#define lgetxattr(p, n, b, s) getxattr(p, n, b, s, 0, XATTR_NOFOLLOW)
#define lsetxattr(p, n, b, s, f) setxattr(p, n, b, s, 0, (f) | XATTR_NOFOLLOW)
#ifndef ST_NOEXEC
#define ST_NOEXEC MNT_NOEXEC
#endif
#ifndef ST_RDONLY
#define ST_RDONLY MNT_RDONLY
#endif
#ifndef ST_NOSUID
#define ST_NOSUID MNT_NOSUID
#endif
#ifndef CLOCK_BOOTTIME
#define CLOCK_BOOTTIME CLOCK_MONOTONIC
#endif
#ifndef TIMER_ABSTIME
#define TIMER_ABSTIME 1
#endif
static int clock_nanosleep(clockid_t clock, int flags,
			   const struct timespec *request, struct timespec *remain)
{
	struct timespec now, delta = *request;

	if (!(flags & TIMER_ABSTIME))
		return nanosleep(&delta, remain);
	clock_gettime(clock, &now);
	delta.tv_sec -= now.tv_sec;
	delta.tv_nsec -= now.tv_nsec;
	if (delta.tv_nsec < 0) {
		delta.tv_nsec += 1000000000;
		delta.tv_sec--;
	}
	if (delta.tv_sec < 0)
		return 0;
	return nanosleep(&delta, remain);
}
static int setns(int fd, int nstype)
{
	(void)fd;
	(void)nstype;
	errno = ENOSYS;
	return -1;
}
#endif

static long fs_type(const struct statfs *state)
{
#if defined(__linux__)
	return state->f_type;
#else
	(void)state;
	return 0;
#endif
}

#define COLLECTOR "/grizzly-composer/trace-collector"
#define INSTANCE "/grizzly-composer/tracefs/instances/grizzly_composer"
#define BINDER_INSTANCE INSTANCE "_binder"
#define RETRY_INSTANCE INSTANCE "_retry"
#define FATAL_INSTANCE "/grizzly-composer/tracefs/instances/grizzly_composer_fatal"
#define EGL_INSTANCE "/grizzly-composer/tracefs/instances/grizzly_composer_egl"
#define SELINUX_ENFORCE "/grizzly-composer-root/sys/fs/selinux/enforce"
#define RAM_ROOT "/grizzly-composer-root"
#define PID1_ROOT "/proc/1/root"
#define PID1_SELINUX_ENFORCE PID1_ROOT "/sys/fs/selinux/enforce"
#define LOGD_READER PID1_ROOT "/dev/socket/logdr"
#define HWC_COMMAND "/vendor/bin/hw/android.hardware.composer.drm-hwc3-service"
#define LATE_USB_MARKER "/grizzly-inventory/ram-composer-late-usb"
/* Only the v19-observed complete scan of two current-namespace FDs permits
 * this read-only fallback. It never guesses that a missing FD is default. */
#define PID1_CURRENT_ONLY (-2)
#define EXPORT_DEADLINE 42
#define LATE_USB_EXPORT_DEADLINE 50
#define MAX_LINES 262144
#define MAX_ATTEMPTS 64
#define MAX_TARGET_ATTEMPTS 64
#define MAX_AVC_CALLS 16
#define MAX_PARENT_QUERIES 4
#define MAX_SETNS_EVENTS 64
#define MAX_LOGD_PACKETS 4096
#define MAX_LOGD_REPORTS 64
#define MAX_LOGD_PACKET_BYTES (5 * 1024)
#ifndef MSG_NOSIGNAL
#define MSG_NOSIGNAL 0
#endif

struct stage_result {
    unsigned int count;
    long first_result;
};

struct avc_call {
    unsigned int ssid, tsid, tclass, requested;
    long result;
    bool returned;
};

struct transition_args {
    unsigned int ssid, tsid, tclass;
};

struct sidtab_sample {
    unsigned int sid, count, user, role, type, len;
    int tid;
    bool conflict, tid_conflict;
};

struct setns_event {
    int tid;
    unsigned int fd, nstype, before, after;
    unsigned int switch_count, switch_seen;
    long result;
    unsigned int record;
    bool returned;
};

struct parent_query {
    struct transition_args args;
    char source[96], target[96];
};

struct attempt {
    int tid;
    unsigned int enter_record;
    char path[192];
    long result;
    bool returned;
    char main_path[192];
    long main_result;
    unsigned int main_opens;
    bool main_pending;
    bool main_returned;
    struct stage_result creds;
    unsigned int file_samples, file_dev;
    unsigned long long file_ino, file_magic, file_size;
    bool file_conflict;
    unsigned int mount_samples, mount_id, mount_ns;
    bool mount_conflict, mount_invalid;
    struct stage_result selinux;
    struct stage_result transition;
    struct transition_args kernel_transition;
    unsigned int kernel_transition_count;
    struct parent_query parent_queries[MAX_PARENT_QUERIES];
    unsigned int parent_query_count;
    struct stage_result nnp;
    struct stage_result avc;
    struct avc_call avc_calls[MAX_AVC_CALLS];
    unsigned int avc_call_count;
    bool avc_overflow, avc_unpaired;
    struct stage_result check;
    struct stage_result file_creds;
    char interpreter[192];
    long interpreter_result;
    unsigned int interpreter_opens;
    bool interpreter_pending;
    bool interpreter_returned;
};

static bool stock_init_path(const char *path)
{
    const char suffix[] = "/system/bin/init";
    size_t length = strlen(path), suffix_length = sizeof(suffix) - 1;
    return length >= suffix_length &&
           !strcmp(path + length - suffix_length, suffix);
}

static int log_fd = -1;

static void trace_log(const char *message)
{
    char line[320];
    int count = snprintf(line, sizeof(line), "<6>grizzly-composer-exec: %s\n", message);
    if (log_fd >= 0 && count > 0 && count < (int)sizeof(line))
        (void)write(log_fd, line, (size_t)count);
}

/* A separate non-overwriting buffer survives loss in the noisy exec trace.
 * The tracefs event itself is filtered to display-domain fatal messages;
 * this reader validates and bounds what reaches the private kernel log. */
static void collect_fatal_trace(FILE *source)
{
    char line[2048], report[320];
    unsigned int lines = 0, hits = 0, reported = 0, present = 0, written = 0;
    bool header_seen = false;
    bool complete = true;
    while (fgets(line, sizeof(line), source)) {
        if (++lines > 4096 || !strchr(line, '\n') || strstr(line, "LOST EVENTS")) {
            complete = false;
            break;
        }
        if (line[0] == '#') {
            if (sscanf(line, "# entries-in-buffer/entries-written: %u/%u",
                       &present, &written) == 2)
                header_seen = true;
            continue;
        }
        char *event = strstr(line, "fatal_log: ");
        if (!event)
            continue;
        const char *comm = strstr(event, "comm=\"surfaceflinger\"") ?
                           "surfaceflinger" :
                           strstr(event, "comm=\"RenderEngine\"") ?
                           "RenderEngine" : NULL;
        if (!comm || !strstr(event, "prio=7 ")) {
            complete = false;
            continue;
        }
        char *message = strstr(event, "msg=\"");
        if (!message) {
            complete = false;
            continue;
        }
        message += sizeof("msg=\"") - 1;
        hits++;
        if (reported == 4)
            continue;
        char sanitized[201];
        size_t used = 0;
        while (*message && *message != '\n' && *message != '"' &&
               used < sizeof(sanitized) - 1) {
            unsigned char ch = (unsigned char)*message++;
            sanitized[used++] = ch >= 32 && ch < 127 ? (char)ch : ' ';
        }
        sanitized[used] = '\0';
        if (!used) {
            complete = false;
            continue;
        }
        snprintf(report, sizeof(report), "display fatal comm=%s message=%s%s",
                 comm, sanitized, used == sizeof(sanitized) - 1 ? " [bounded]" : "");
        trace_log(report);
        reported++;
    }
    if (ferror(source))
        complete = false;
    complete = complete && header_seen && present == written;
    snprintf(report, sizeof(report),
             "display fatal uprobe hits=%u reported=%u complete=%d",
             hits, reported, complete);
    trace_log(report);
}

static void read_fatal_trace(void)
{
    FILE *source = fopen(FATAL_INSTANCE "/trace", "r");
    if (!source) {
        trace_log("display fatal trace unavailable");
        return;
    }
    collect_fatal_trace(source);
    fclose(source);
}

static bool known_bad_attribute_site(unsigned int site)
{
    switch (site) {
    case 0x33a5c: case 0x33ab0: case 0x33dd8: case 0x33e2c:
    case 0x33e80: case 0x33ed4: case 0x33f28: case 0x34038:
    case 0x3408c: case 0x340e0: case 0x34300: case 0x34354:
    case 0x343a8: case 0x343fc:
        return true;
    default:
        return false;
    }
}

/* A second instance uses the same verified liblog probe but selects only
 * warning/error output from the two display tasks. It does not call
 * eglGetError(), which would consume the thread's EGL error state. */
static void collect_egl_trace(FILE *source)
{
    char line[2048], report[320];
    unsigned int lines = 0, hits = 0, reported = 0, context_hits = 0;
    unsigned int context_reported = 0, attribute_hits = 0;
    unsigned int attribute_reported = 0, present = 0, written = 0;
    unsigned int site_hits = 0, site_reported = 0, api_hits = 0;
    unsigned int api_reported = 0, variant_hits = 0, variant_reported = 0;
    bool header_seen = false, complete = true;
    while (fgets(line, sizeof(line), source)) {
        if (++lines > 8192 || !strchr(line, '\n') || strstr(line, "LOST EVENTS")) {
            complete = false;
            break;
        }
        if (line[0] == '#') {
            if (sscanf(line, "# entries-in-buffer/entries-written: %u/%u",
                       &present, &written) == 2)
                header_seen = true;
            continue;
        }
        char *site_event = strstr(line, "bad_attr_");
        if (site_event) {
            unsigned int site;
            int end = 0, tid;
            char *task = strstr(line, "RenderEngine-");
            if (!task || sscanf(task, "RenderEngine-%d", &tid) != 1 ||
                tid <= 0 || !strstr(site_event, "comm=\"RenderEngine\"") ||
                sscanf(site_event, "bad_attr_%x:%n", &site, &end) != 1 ||
                !end || !known_bad_attribute_site(site)) {
                complete = false;
                continue;
            }
            site_hits++;
            if (site_reported < 16) {
                snprintf(report, sizeof(report),
                         "display IMGeglCreateContext bad-attribute branch tid=%d site=0x%05x",
                         tid, site);
                trace_log(report);
                site_reported++;
            } else {
                complete = false;
            }
            continue;
        }
        char *api = strstr(line, "context_api: ");
        if (api) {
            unsigned int key, mode;
            int tid;
            char *task = strstr(line, "RenderEngine-");
            char *key_text = strstr(api, "key=");
            char *mode_text = strstr(api, "mode=");
            if (!task || sscanf(task, "RenderEngine-%d", &tid) != 1 ||
                tid <= 0 || !strstr(api, "comm=\"RenderEngine\"") ||
                !key_text || sscanf(key_text, "key=%x", &key) != 1 ||
                (key != 0x3098 && key != 0x30fb) ||
                !mode_text || sscanf(mode_text, "mode=%x", &mode) != 1) {
                complete = false;
                continue;
            }
            api_hits++;
            if (api_reported < 8) {
                snprintf(report, sizeof(report),
                         "display IMGeglCreateContext api-mode tid=%d key=0x%04x mode=%u",
                         tid, key, mode);
                trace_log(report);
                api_reported++;
            } else {
                complete = false;
            }
            continue;
        }
        char *variant = strstr(line, "variant_result: ");
        if (variant) {
            unsigned int result;
            int tid;
            char *task = strstr(line, "RenderEngine-");
            char *value = strstr(variant, "result=");
            if (!task || sscanf(task, "RenderEngine-%d", &tid) != 1 ||
                tid <= 0 || !strstr(variant, "comm=\"RenderEngine\"") ||
                !value || sscanf(value, "result=%x", &result) != 1) {
                complete = false;
                continue;
            }
            variant_hits++;
            if (variant_reported < 8) {
                snprintf(report, sizeof(report),
                         "display IMGeglCreateContext variant-result tid=%d status=0x%04x",
                         tid, result);
                trace_log(report);
                variant_reported++;
            } else {
                complete = false;
            }
            continue;
        }
        char *attribute = strstr(line, "context_attribute: ");
        if (attribute) {
            unsigned int key, value;
            int tid;
            char *task = strstr(line, "RenderEngine-");
            char *key_text = strstr(attribute, "key=");
            char *value_text = strstr(attribute, "val=");
            if (!task || sscanf(task, "RenderEngine-%d", &tid) != 1 ||
                tid <= 0 || !strstr(attribute, "comm=\"RenderEngine\"") ||
                !key_text || !value_text ||
                sscanf(key_text, "key=%x", &key) != 1 ||
                sscanf(value_text, "val=%x", &value) != 1) {
                complete = false;
                continue;
            }
            attribute_hits++;
            if (attribute_reported < 16) {
                snprintf(report, sizeof(report),
                         "display IMGeglCreateContext attribute tid=%d key=0x%04x value=0x%04x",
                         tid, key, value);
                trace_log(report);
                attribute_reported++;
            }
            continue;
        }
        char *failure = strstr(line, "context_failure: ");
        if (failure) {
            unsigned int code;
            int tid;
            char *task = strstr(line, "RenderEngine-");
            char *status = strstr(failure, "err=");
            if (!task || sscanf(task, "RenderEngine-%d", &tid) != 1 ||
                tid <= 0 || !strstr(failure, "comm=\"RenderEngine\"") ||
                !status || sscanf(status, "err=%x", &code) != 1) {
                complete = false;
                continue;
            }
            context_hits++;
            if (context_reported < 8) {
                snprintf(report, sizeof(report),
                         "display IMGeglCreateContext null-return tid=%d status=0x%04x",
                         tid, code);
                trace_log(report);
                context_reported++;
            }
            continue;
        }
        char *event = strstr(line, "fatal_log: ");
        if (!event)
            continue;
        const char *comm = strstr(event, "comm=\"surfaceflinger\"") ?
                           "surfaceflinger" :
                           strstr(event, "comm=\"RenderEngine\"") ?
                           "RenderEngine" : NULL;
        const char *level = strstr(event, "prio=5 ") ? "W" :
                            strstr(event, "prio=6 ") ? "E" : NULL;
        char *message = strstr(event, "msg=\"");
        if (!comm || !level || !message) {
            complete = false;
            continue;
        }
        message += sizeof("msg=\"") - 1;
        hits++;
        if (reported == 12)
            continue;
        char sanitized[201];
        size_t used = 0;
        while (*message && *message != '\n' && *message != '"' &&
               used < sizeof(sanitized) - 1) {
            unsigned char ch = (unsigned char)*message++;
            sanitized[used++] = ch >= 32 && ch < 127 ? (char)ch : ' ';
        }
        sanitized[used] = '\0';
        if (!used) {
            complete = false;
            continue;
        }
        snprintf(report, sizeof(report), "display EGL log level=%s comm=%s message=%s%s",
                 level, comm, sanitized, used == sizeof(sanitized) - 1 ? " [bounded]" : "");
        trace_log(report);
        reported++;
    }
    if (ferror(source))
        complete = false;
    complete = complete && header_seen && present == written;
    snprintf(report, sizeof(report),
             "display EGL log uprobe hits=%u reported=%u complete=%d",
             hits, reported, complete);
    trace_log(report);
    snprintf(report, sizeof(report),
             "display IMGeglCreateContext failure hits=%u reported=%u complete=%d",
             context_hits, context_reported, complete);
    trace_log(report);
    snprintf(report, sizeof(report),
             "display IMGeglCreateContext attribute hits=%u reported=%u complete=%d",
             attribute_hits, attribute_reported, complete);
    trace_log(report);
    snprintf(report, sizeof(report),
             "display IMGeglCreateContext bad-attribute branch hits=%u reported=%u complete=%d",
             site_hits, site_reported, complete);
    trace_log(report);
    snprintf(report, sizeof(report),
             "display IMGeglCreateContext api-mode hits=%u reported=%u complete=%d",
             api_hits, api_reported, complete);
    trace_log(report);
    snprintf(report, sizeof(report),
             "display IMGeglCreateContext variant-result hits=%u reported=%u complete=%d",
             variant_hits, variant_reported, complete);
    trace_log(report);
}

/* Keep original monotonic times and TIDs for matching kernel failures.
 * No arbitrary paths, task names, pointers or transaction data in kmsg. */
static bool binder_event(char *line, char *report, size_t size, const char *label)
{
    char *cpu = strstr(line, "[");
    if (!cpu)
        return false;
    *cpu = 0;
    char *task = strrchr(line, '-');
    int tid, end = 0;
    unsigned int sec, usec;
    char event[24], detail[112] = "";
    if (!task || sscanf(task + 1, "%d %n", &tid, &end) != 1 ||
        tid <= 0 || !end || task[1 + end])
        return false;
    end = 0;
    if (sscanf(cpu + 1, "%*u] %*s %u.%6u: %23[a-z_]:%n",
               &sec, &usec, event, &end) != 3 || !end || cpu[end] != ':')
        return false;
    char *args = strchr(cpu + 1 + end, ')');
    if (!args)
        return false;
    args++;
    args[strcspn(args, "\n")] = 0;
    if (!strcmp(event, "vendor_open") || !strcmp(event, "system_open")) {
        if (!strcmp(args, " driver=\"/dev/vndbinder\""))
            strcpy(detail, " driver=/dev/vndbinder");
        else if (!strcmp(args, " driver=\"/dev/binder\""))
            strcpy(detail, " driver=/dev/binder");
        else
            return false;
    } else if (!strcmp(event, "vendor_fd") || !strcmp(event, "system_fd")) {
        int fd;
        end = 0;
        if (sscanf(args, " fd=%d%n", &fd, &end) != 1 || !end || args[end])
            return false;
        snprintf(detail, sizeof(detail), " fd=%d", fd);
    } else if (!strcmp(event, "vendor_ping") || !strcmp(event, "system_ping")) {
        if (strcmp(args, " handle=0 code=1599098439"))
            return false;
    } else if (!strncmp(event, "ctx_", 4)) {
        char ctx[12];
        end = 0;
        if (sscanf(args, " ctx=\"%11[a-z]\"%n", ctx, &end) != 1 || !end ||
            (strcmp(ctx, "binder") && strcmp(ctx, "vndbinder") && strcmp(ctx, "hwbinder")))
            return false;
        args += end;
        if (!strcmp(event, "ctx_register")) {
            int rc;
            end = 0;
            if (sscanf(args, " rc=%5d%n", &rc, &end) != 1 || !end ||
                args[end] || rc > 0 || rc < -4095)
                return false;
            snprintf(detail, sizeof(detail), " ctx=%s rc=%d", ctx, rc);
        } else if (!strcmp(event, "ctx_empty") && !strcmp(args, " handle=0 code=1599098439")) {
            snprintf(detail, sizeof(detail), " ctx=%s", ctx);
        } else if (!strcmp(event, "ctx_lookup") &&
                   (!strcmp(args, " handle=0 code=1599098439 result=0") ||
                    !strcmp(args, " handle=0 code=1599098439 result=29189"))) {
            snprintf(detail, sizeof(detail), " ctx=%s%s", ctx, strrchr(args, ' '));
        } else {
            return false;
        }
    } else if (!strcmp(event, "sm_installed") ||
               !strcmp(event, "prop_metadata") ||
               !strcmp(event, "prop_nodes") ||
               !strcmp(event, "prop_serialized") ||
               !strcmp(event, "prop_contexts") ||
               !strcmp(event, "sm_recheck")) {
        if (strcmp(args, " rc=0") && strcmp(args, " rc=1"))
            return false;
        strcpy(detail, args);
    } else if (!strcmp(event, "prop_dir")) {
        const char *keys[] = { " dev=", " ino=", " mode=", " uid=", " gid=" };
        unsigned long long values[5];
        for (size_t i = 0; i < sizeof(keys) / sizeof(*keys); i++) {
            size_t len = strlen(keys[i]);
            if (strncmp(args, keys[i], len) || !isdigit((unsigned char)args[len]))
                return false;
            errno = 0;
            values[i] = strtoull(args + len, &args, 10);
            if (errno || (i >= 2 && values[i] > UINT32_MAX))
                return false;
        }
        if (*args || !values[1] || (values[2] & ~07777ULL) != S_IFDIR)
            return false;
        snprintf(detail, sizeof(detail), " dev=%llu ino=%llu mode=%04llo uid=%llu gid=%llu",
                 values[0], values[1], values[2] & 07777, values[3], values[4]);
    } else if (!strcmp(event, "prop_stat") ||
               !strcmp(event, "prop_access") ||
               !strcmp(event, "prop_init")) {
        if (strcmp(args, " rc=0") && strcmp(args, " rc=-1"))
            return false;
        strcpy(detail, args);
    } else if (!strcmp(event, "color_added") ||
               !strcmp(event, "ndk_added") ||
               !strcmp(event, "sm_access") ||
               !strcmp(event, "sm_driver_access") ||
               !strcmp(event, "sm_atfork_done") ||
               !strcmp(event, "sm_connected") ||
               !strcmp(event, "color_status") ||
               !strcmp(event, "hal_loader") ||
               !strcmp(event, "hal_initialized") ||
               !strcmp(event, "hal_published") ||
               !strcmp(event, "client_error_a") ||
               !strcmp(event, "client_error_b")) {
        /* Signed w0, including INT32_MIN on a null color lookup. */
        if (strncmp(args, " rc=", 4))
            return false;
        char *tail;
        errno = 0;
        long rc = strtol(args + 4, &tail, 10);
        if (errno || tail == args + 4 || *tail || rc < INT32_MIN || rc > INT32_MAX)
            return false;
        snprintf(detail, sizeof(detail), " rc=%ld", rc);
        if (strcmp(args, detail))
            return false;
    } else if (!strcmp(event, "color_call") ||
               !strcmp(event, "ndk_manager") ||
               !strcmp(event, "ndk_acquired") ||
               !strcmp(event, "ndk_add") ||
               !strcmp(event, "sm_once") ||
               !strcmp(event, "sm_resolved") ||
               !strcmp(event, "sm_wait_enter") ||
               !strcmp(event, "sm_wait_done") ||
               !strcmp(event, "sm_process") ||
               !strcmp(event, "sm_process_done") ||
               !strcmp(event, "sm_atfork") ||
               !strcmp(event, "sm_lock") ||
               !strcmp(event, "sm_locked") ||
               !strcmp(event, "sm_context") ||
               !strcmp(event, "sm_rpc") ||
               !strcmp(event, "sm_retry") ||
               !strcmp(event, "color_return") ||
               !strcmp(event, "color_add") ||
               !strcmp(event, "color_check") ||
               !strcmp(event, "color_found") ||
               !strcmp(event, "color_missing") ||
               !strcmp(event, "hal_init") ||
               !strcmp(event, "hal_plugin") ||
               !strcmp(event, "hal_device") ||
               !strcmp(event, "hal_no_device") ||
               !strcmp(event, "hal_publish") ||
               !strcmp(event, "hal_join") ||
               !strcmp(event, "client_create") ||
               !strcmp(event, "client_ok")) {
        if (*args)
            return false;
    } else {
        return false;
    }
    snprintf(report, size, "%s tid=%d mono=%u.%06u %s%s", label, tid, sec, usec, event, detail);
    return true;
}

static bool binder_profile(FILE *source)
{
    const char *names[] = { "ctx_register", "ctx_empty", "ctx_lookup" };
    unsigned int seen = 0;
    char line[256], name[80];
    unsigned long hits, missed;

    while (fgets(line, sizeof(line), source)) {
        int end = 0;
        if (!strchr(line, '\n') || sscanf(line, "%79s", name) != 1)
            return false;
        for (size_t i = 0; i < sizeof(names) / sizeof(*names); i++) {
            if (strcmp(name, names[i]))
                continue;
            if ((seen & (1u << i)) ||
                sscanf(line, "%*s %lu %lu %n", &hits, &missed, &end) != 2 ||
                !end || line[end] || missed || (!i && !hits))
                return false;
            seen |= 1u << i;
        }
    }
    return !ferror(source) && seen == 7;
}

enum binder_capture { BINDER_GATE, BINDER_STARTUP, BINDER_RETRIES };

static bool collect_binder_trace(FILE *source, bool profile_ok, enum binder_capture capture)
{
    const bool gate = capture == BINDER_GATE;
    const bool retries = capture == BINDER_RETRIES;
    const char *label = retries ? "BinderRetry" : "Binder";
    const unsigned int limit = retries ? 64 : 256;
    char line[1024], report[192];
    unsigned int present = 0, written = 0, lines = 0, hits = 0, reported = 0;
    bool header = false, complete = profile_ok;
    unsigned int registrations = 0, system_registrations = 0;
    while (fgets(line, sizeof(line), source)) {
        if (++lines > 4096 || !strchr(line, '\n') || strstr(line, "LOST EVENTS")) {
            complete = false;
            break;
        }
        if (*line == '#') {
            if (sscanf(line, "# entries-in-buffer/entries-written: %u/%u",
                       &present, &written) == 2)
                header = true;
            continue;
        }
        if (!binder_event(line, report, sizeof(report), label)) {
            complete = false;
            continue;
        }
        hits++;
        if (reported < limit) {
            if (!gate)
                trace_log(report);
            if (strstr(report, " ctx_register ctx=binder rc=0"))
                system_registrations++;
            if (strstr(report, " ctx_register ctx=vndbinder rc=0")) {
                if (gate && system_registrations != 1)
                    complete = false;
                registrations++;
            }
            if (gate && (strstr(report, " color_") || strstr(report, " hal_") ||
                         strstr(report, " client_")))
                complete = false;
            reported++;
        }
    }
    complete = complete && header && !ferror(source) && present == written &&
               hits == written && reported == hits;
    if (gate)
        return complete && system_registrations == 1 && registrations == 1;
    snprintf(report, sizeof(report),
             "%s hits=%u written=%u reported=%u complete=%d",
             label, hits, written, reported, complete);
    trace_log(report);
    return complete;
}

/* D1 PROP_MSG_SETPROP2. Only a fixed, nonpersistent readiness flag. */
#ifdef VND_MANAGER_GATE
static bool send_ready(int fd)
{
    static const char key[] = "sys.grizzly.vnd_registered";
    static const char value[] = "true";
    uint32_t packet[] = { 0x20001, sizeof(key) - 1, sizeof(value) - 1 };
    uint32_t reply;
    return send(fd, packet, 8, MSG_NOSIGNAL) == 8 &&
           send(fd, key, sizeof(key) - 1, MSG_NOSIGNAL) == sizeof(key) - 1 &&
           send(fd, packet + 2, 4, MSG_NOSIGNAL) == 4 &&
           send(fd, value, sizeof(value) - 1, MSG_NOSIGNAL) == sizeof(value) - 1 &&
           recv(fd, &reply, sizeof(reply), MSG_WAITALL) == sizeof(reply) && !reply;
}

static void report_context(const char *name, const char *path);

/* Snapshot the fixed PID 1 paths before releasing graphics. The libc
 * probe supplies the independent per-client directory identity. */
static void report_property_paths(void)
{
    static const char *const paths[] = {
        PID1_ROOT "/dev/__properties__",
        PID1_ROOT "/dev/__properties__/property_info",
        PID1_ROOT "/dev/__properties__/properties_serial",
        PID1_ROOT "/dev/__properties__/u:object_r:servicemanager_prop:s0",
    };
    static const char *const names[] = {
        "directory", "property_info", "properties_serial", "servicemanager_prop",
    };
    _Static_assert(sizeof(paths) / sizeof(*paths) == sizeof(names) / sizeof(*names),
                   "property snapshot names");
    for (size_t i = 0; i < sizeof(paths) / sizeof(*paths); i++) {
        struct stat st;
        char report[192];
        if (lstat(paths[i], &st) < 0) {
            snprintf(report, sizeof(report), "properties pid1 %s stat failed errno=%d",
                     names[i], errno);
        } else if (i ? !S_ISREG(st.st_mode) : !S_ISDIR(st.st_mode)) {
            snprintf(report, sizeof(report), "properties pid1 %s unexpected type", names[i]);
            trace_log(report);
            if (!i)
                return;
            continue;
        } else {
            snprintf(report, sizeof(report),
                     "properties pid1 %s dev=%llu ino=%llu mode=%04o uid=%u gid=%u",
                     names[i], (unsigned long long)st.st_dev, (unsigned long long)st.st_ino,
                     (unsigned int)st.st_mode & 07777, (unsigned int)st.st_uid,
                     (unsigned int)st.st_gid);
        }
        trace_log(report);
        report_context(names[i], paths[i]);
    }
}

static bool release_graphics(void)
{
    /* A non-consuming snapshot. Close trace before releasing init so
     * the same instance records the first Composer transaction. */
    FILE *profile = fopen("/grizzly-composer/tracefs/kprobe_profile", "r");
    if (!profile)
        return false;
    bool ok = binder_profile(profile);
    fclose(profile);
    FILE *source = fopen(BINDER_INSTANCE "/trace", "r");
    if (!source)
        return false;
    ok = collect_binder_trace(source, ok, BINDER_GATE);
    fclose(source);
    if (!ok)
        return false;
    trace_log("Binder gate verified vndbinder registration before graphics");
    report_property_paths();
    struct sockaddr_un address = {
        .sun_family = AF_UNIX,
        .sun_path = PID1_ROOT "/dev/socket/property_service_for_system",
    };
    struct timeval limit = { .tv_sec = 1 };
    struct ucred peer;
    socklen_t len = sizeof(peer);
    int fd = socket(AF_UNIX, SOCK_STREAM | SOCK_CLOEXEC, 0);
    if (fd < 0)
        return false;
    ok = !setsockopt(fd, SOL_SOCKET, SO_RCVTIMEO, &limit, sizeof(limit)) &&
         !setsockopt(fd, SOL_SOCKET, SO_SNDTIMEO, &limit, sizeof(limit)) &&
         !connect(fd, (struct sockaddr *)&address, sizeof(address)) &&
         !getsockopt(fd, SOL_SOCKET, SO_PEERCRED, &peer, &len) &&
         len == sizeof(peer) && peer.pid == 1 && peer.uid == 0 && send_ready(fd);
    close(fd);
    return ok;
}
#endif

static void read_egl_trace(void)
{
    FILE *source = fopen(EGL_INSTANCE "/trace", "r");
    if (!source) {
        trace_log("display EGL log trace unavailable");
        return;
    }
    collect_egl_trace(source);
    fclose(source);
}

/* AOSP's logdr sends one logger_entry and text payload per seqpacket. This
 * reader copies only bounded diagnostic lines into the private pstore log;
 * it neither changes logd's buffers nor opens any disk or display register. */
struct logd_entry {
    uint16_t len, hdr_size;
    int32_t pid;
    uint32_t tid, sec, nsec, lid, uid;
};

static bool relevant_log_tag(const char *tag, unsigned char priority)
{
    if (priority < 5 || priority > 8)
        return false;
    return !strcasecmp(tag, "SurfaceFlinger") || !strcasecmp(tag, "libc") ||
           !strcasecmp(tag, "DEBUG") || !strcasecmp(tag, "RenderEngine") ||
           !strcasecmp(tag, "HWComposer") || !strcasecmp(tag, "ServiceManager") ||
           !strcasecmp(tag, "servicemanager") || strstr(tag, "composer") ||
           strstr(tag, "Composer") || strstr(tag, "drm_hwcomposer");
}

static bool format_logd_packet(const unsigned char *packet, size_t count,
                               char report[320])
{
    struct logd_entry header;
    if (count < sizeof(header))
        return false;
    memcpy(&header, packet, sizeof(header));
    if (header.hdr_size < sizeof(header) || header.hdr_size > count ||
        header.len < 4 || (size_t)header.len != count - header.hdr_size ||
        (header.lid != 0 && header.lid != 3 && header.lid != 4))
        return false;
    const unsigned char *payload = packet + header.hdr_size;
    const unsigned char *tag_end = memchr(payload + 1, 0, header.len - 1);
    if (!tag_end || tag_end == payload + 1 || tag_end - (payload + 1) > 47)
        return false;
    char tag[48];
    size_t tag_size = (size_t)(tag_end - (payload + 1));
    for (size_t i = 0; i < tag_size; i++)
        if (!(isalnum(payload[1 + i]) || strchr("._-/", payload[1 + i])))
            return false;
    memcpy(tag, payload + 1, tag_size);
    tag[tag_size] = '\0';
    if (!relevant_log_tag(tag, payload[0]))
        return false;
    const unsigned char *message = tag_end + 1;
    size_t remaining = header.len - (size_t)(message - payload);
    const unsigned char *message_end = memchr(message, 0, remaining);
    if (!message_end || message_end == message)
        return false;
    char sanitized[181];
    size_t size = (size_t)(message_end - message);
    if (size > sizeof(sanitized) - 1)
        size = sizeof(sanitized) - 1;
    for (size_t i = 0; i < size; i++)
        sanitized[i] = message[i] >= 32 && message[i] < 127 ? (char)message[i] : ' ';
    sanitized[size] = '\0';
    int written = snprintf(report, 320, "logd lid=%u prio=%u pid=%d tag=%s msg=%s",
                           header.lid, payload[0], header.pid, tag, sanitized);
    return written > 0 && written < 320;
}

static void collect_logd(void)
{
    struct stat st;
    char report[320];
    if (lstat(LOGD_READER, &st) < 0 || !S_ISSOCK(st.st_mode)) {
        snprintf(report, sizeof(report), "logdr socket unavailable errno=%d", errno);
        trace_log(report);
        return;
    }
    struct sockaddr_un address = { .sun_family = AF_UNIX };
    if (sizeof(LOGD_READER) > sizeof(address.sun_path)) {
        trace_log("logdr socket path too long");
        return;
    }
    memcpy(address.sun_path, LOGD_READER, sizeof(LOGD_READER));
    int fd = socket(AF_UNIX, SOCK_SEQPACKET, 0);
    struct timeval timeout = { .tv_sec = 2 };
    if (fd < 0 || fcntl(fd, F_SETFD, FD_CLOEXEC) < 0 ||
        setsockopt(fd, SOL_SOCKET, SO_RCVTIMEO, &timeout, sizeof(timeout)) < 0 ||
        setsockopt(fd, SOL_SOCKET, SO_SNDTIMEO, &timeout, sizeof(timeout)) < 0 ||
        connect(fd, (struct sockaddr *)&address, sizeof(address)) < 0) {
        snprintf(report, sizeof(report), "logdr connect failed errno=%d", errno);
        trace_log(report);
        if (fd >= 0) close(fd);
        return;
    }
    static const char request[] = "dumpAndClose lids=0,3,4 tail=2048";
    if (send(fd, request, sizeof(request) - 1, MSG_NOSIGNAL) != sizeof(request) - 1) {
        snprintf(report, sizeof(report), "logdr request failed errno=%d", errno);
        trace_log(report);
        close(fd);
        return;
    }
    unsigned int packets = 0, reports = 0, invalid = 0;
    unsigned char packet[MAX_LOGD_PACKET_BYTES];
    while (packets < MAX_LOGD_PACKETS && reports < MAX_LOGD_REPORTS) {
        ssize_t size = recv(fd, packet, sizeof(packet), MSG_TRUNC);
        if (size <= 0) {
            if (size < 0) {
                snprintf(report, sizeof(report), "logdr receive ended errno=%d", errno);
                trace_log(report);
            }
            break;
        }
        packets++;
        if (size > (ssize_t)sizeof(packet)) {
            invalid++;
            continue;
        }
        if (format_logd_packet(packet, (size_t)size, report)) {
            trace_log(report);
            reports++;
        }
    }
    close(fd);
    snprintf(report, sizeof(report), "logdr packets=%u reports=%u oversized=%u bounded=%d",
             packets, reports, invalid,
             packets == MAX_LOGD_PACKETS || reports == MAX_LOGD_REPORTS);
    trace_log(report);
}

static void inspect_composer_binder_fds(void)
{
    struct stat binder, vendor_binder, target;
    bool normal = lstat(PID1_ROOT "/dev/binder", &binder) == 0 && S_ISCHR(binder.st_mode);
    bool vendor = lstat(PID1_ROOT "/dev/vndbinder", &vendor_binder) == 0 &&
                  S_ISCHR(vendor_binder.st_mode);
    DIR *processes = opendir("/proc");
    if (!processes) {
        trace_log("composer binder proc scan unavailable");
        return;
    }
    char path[128], command[128], report[320];
    unsigned int scanned = 0, matched = 0;
    struct dirent *entry;
    while ((entry = readdir(processes)) != NULL && scanned < 32768) {
        if (!isdigit((unsigned char)entry->d_name[0]))
            continue;
        size_t pid_length = strlen(entry->d_name);
        if (pid_length > 8 || strspn(entry->d_name, "0123456789") != pid_length)
            continue;
        char pid[9];
        memcpy(pid, entry->d_name, pid_length + 1);
        scanned++;
        snprintf(path, sizeof(path), "/proc/%s/cmdline", pid);
        int fd = open(path, O_RDONLY | O_CLOEXEC | O_NOFOLLOW);
        if (fd < 0)
            continue;
        ssize_t length = read(fd, command, sizeof(command));
        close(fd);
        if (length <= 0 || !memchr(command, '\0', (size_t)length) ||
            strcmp(command, HWC_COMMAND))
            continue;
        matched++;
        unsigned int plain = 0, vnd = 0, other = 0, entries = 0, errors = 0;
        snprintf(path, sizeof(path), "/proc/%s/fd", pid);
        DIR *fds = opendir(path);
        if (!fds) {
            snprintf(report, sizeof(report), "composer pid=%s fd scan errno=%d",
                     pid, errno);
            trace_log(report);
            continue;
        }
        struct dirent *item;
        while ((item = readdir(fds)) != NULL && entries < 1024) {
            if (!isdigit((unsigned char)item->d_name[0]))
                continue;
            size_t fd_length = strlen(item->d_name);
            if (fd_length > 8 || strspn(item->d_name, "0123456789") != fd_length)
                continue;
            char descriptor[9];
            memcpy(descriptor, item->d_name, fd_length + 1);
            entries++;
            snprintf(path, sizeof(path), "/proc/%s/fd/%s", pid, descriptor);
            if (stat(path, &target) < 0) {
                errors++;
                continue;
            }
            if (!S_ISCHR(target.st_mode))
                continue;
            if (normal && target.st_rdev == binder.st_rdev)
                plain++;
            else if (vendor && target.st_rdev == vendor_binder.st_rdev)
                vnd++;
            else if (major(target.st_rdev) == 10)
                other++;
        }
        closedir(fds);
        snprintf(report, sizeof(report),
                 "composer pid=%s binder=%u vndbinder=%u other-misc=%u fds=%u errors=%u bounded=%d",
                 pid, plain, vnd, other, entries, errors, entries == 1024);
        trace_log(report);
    }
    closedir(processes);
    snprintf(report, sizeof(report), "composer binder scan processes=%u matches=%u nodes=%d/%d",
             scanned, matched, normal, vendor);
    trace_log(report);
}

static bool parse_record(char *line, int *tid, char event[40], char **data)
{
    char *cpu = strstr(line, " ["), *dash, *end;
    int offset = 0;
    double timestamp;

    if (!cpu || sscanf(cpu, " [%*d] %*s %lf: %39[^:]: %n",
                       &timestamp, event, &offset) != 2 || !offset)
        return false;
    *data = cpu + offset;
    *cpu = '\0';
    end = strrchr(line, ')');
    if (end)
        *end = '\0';
    dash = strrchr(line, '-');
    if (!dash)
        return false;
    errno = 0;
    long parsed = strtol(dash + 1, &end, 10);
    if (errno || parsed < 1 || parsed > INT_MAX || (*end && !isspace((unsigned char)*end)))
        return false;
    *tid = (int)parsed;
    *dash = '\0';
    char *comm = line;
    while (isspace((unsigned char)*comm))
        comm++;
    end = comm + strlen(comm);
    while (end > comm && isspace((unsigned char)end[-1]))
        *--end = '\0';
    return strcmp(comm, "init") == 0 || !strcmp(event, "sid_context") ||
           !strcmp(event, "sidtab_context");
}

static bool parse_path(const char *data, char path[192])
{
    const char *field = strstr(data, "filename="), *start, *end;
    if (!field || !(start = strchr(field, '"')) || !(end = strchr(++start, '"')) ||
        start == end || *start != '/' || (size_t)(end - start) >= 192)
        return false;
    const char suffix[] = " (deleted)";
    const char *base_end = end;
    if ((size_t)(end - start) >= sizeof(suffix) - 1 &&
        !memcmp(end - (sizeof(suffix) - 1), suffix, sizeof(suffix) - 1))
        base_end -= sizeof(suffix) - 1;
    for (const char *ch = start; ch < base_end; ch++)
        if (!(isalnum((unsigned char)*ch) || strchr("/_-.+@", *ch)))
            return false;
    if (base_end != end && base_end == start)
        return false;
    memcpy(path, start, (size_t)(end - start));
    path[end - start] = '\0';
    return true;
}

static bool parse_result(const char *data, long *result)
{
    char *end;
    data = strstr(data, "result=");
    if (!data)
        return false;
    data += 7;
    while (isspace((unsigned char)*data))
        data++;
    errno = 0;
    long value;
    if (*data == '-')
        value = strtol(data, &end, 0);
    else
        value = (long)strtoull(data, &end, 0);
    if (errno || data == end || (*end && !isspace((unsigned char)*end)))
        return false;
    *result = value;
    return true;
}

static bool parse_uint_field(const char *data, const char *name, unsigned int *value)
{
    const char *field = strstr(data, name);
    char *end;
    unsigned long parsed;
    if (!field)
        return false;
    field += strlen(name);
    errno = 0;
    parsed = strtoul(field, &end, 0);
    if (errno || field == end || parsed > UINT_MAX ||
        (*end && !isspace((unsigned char)*end)))
        return false;
    *value = (unsigned int)parsed;
    return true;
}

static bool parse_ull_field(const char *data, const char *name,
                            unsigned long long *value)
{
    const char *field = strstr(data, name);
    char *end;
    if (!field)
        return false;
    field += strlen(name);
    errno = 0;
    unsigned long long parsed = strtoull(field, &end, 0);
    if (errno || field == end || (*end && !isspace((unsigned char)*end)))
        return false;
    *value = parsed;
    return true;
}

static bool parse_context(const char *data, char context[96])
{
    const char *field = strstr(data, "context="), *start, *end;
    if (!field || !(start = strchr(field, '"')) ||
        !(end = strchr(++start, '"')) || start == end ||
        (size_t)(end - start) >= 96 || strncmp(start, "u:", 2))
        return false;
    for (const char *ch = start; ch < end; ch++)
        if (!(isalnum((unsigned char)*ch) || *ch == ':' || *ch == '_'))
            return false;
    memcpy(context, start, (size_t)(end - start));
    context[end - start] = '\0';
    return true;
}

static bool capture(FILE *trace)
{
    struct attempt attempts[MAX_ATTEMPTS] = { 0 };
    struct attempt target[MAX_TARGET_ATTEMPTS] = { 0 };
    struct parent_query parent_queries[MAX_PARENT_QUERIES] = { 0 };
    char parent_contexts[2][96] = { 0 };
    char sid29_context[96] = { 0 };
    unsigned int parent_context_count = 0;
    unsigned int parent_query_count = 0;
    unsigned int sid29_count = 0;
    bool sid29_conflict = false;
    struct sidtab_sample sidtab[] = { { .sid = 29 }, { .sid = 618 } };
    struct setns_event setns_events[MAX_SETNS_EVENTS] = { 0 };
    unsigned int setns_count = 0;
    char line[1024], report[320];
    unsigned int present = 0, written = 0, headers = 0, records = 0;
    int count = 0, failed = -1, target_count = 0, target_failed = -1;
    for (unsigned int i = 0; fgets(line, sizeof(line), trace); i++) {
        int tid;
        char event[40], *data;
        if (i == MAX_LINES || !strchr(line, '\n') || strstr(line, "LOST EVENTS"))
            goto fail;
        if (line[0] == '#') {
            if (sscanf(line, "# entries-in-buffer/entries-written: %u/%u",
                       &present, &written) == 2)
                headers++;
            continue;
        }
        if (line[0] == '\n')
            continue;
        records++;
        if (!parse_record(line, &tid, event, &data))
            continue;
        if (!strcmp(event, "setns_enter")) {
            unsigned int fd, nstype;
            if (!parse_uint_field(data, "fd=", &fd) ||
                !parse_uint_field(data, "nstype=", &nstype) ||
                fd > INT_MAX || setns_count == MAX_SETNS_EVENTS)
                goto fail;
            setns_events[setns_count++] = (struct setns_event) {
                .tid = tid, .fd = fd, .nstype = nstype,
                .record = records
            };
        } else if (!strcmp(event, "ns_switch_seen")) {
            for (int j = (int)setns_count - 1; j >= 0; j--) {
                struct setns_event *entry = &setns_events[j];
                if (entry->tid == tid && !entry->returned) {
                    entry->switch_seen++;
                    break;
                }
            }
        } else if (!strcmp(event, "ns_switch")) {
            unsigned int before, after;
            if (!parse_uint_field(data, "before=", &before) ||
                !parse_uint_field(data, "after=", &after))
                goto fail;
            /* The same kernel helper also runs outside setns. Attribute
             * only a call inside this TID's open syscall interval. */
            for (int j = (int)setns_count - 1; j >= 0; j--) {
                struct setns_event *entry = &setns_events[j];
                if (entry->tid != tid || entry->returned)
                    continue;
                if (!entry->switch_count) {
                    entry->before = before;
                    entry->after = after;
                }
                entry->switch_count++;
                break;
            }
        } else if (!strcmp(event, "setns_result")) {
            long result;
            if (!parse_result(data, &result))
                goto fail;
            int open = -1;
            for (int j = (int)setns_count - 1; j >= 0; j--)
                if (setns_events[j].tid == tid && !setns_events[j].returned) {
                    open = j;
                    break;
                }
            if (open < 0)
                goto fail;
            setns_events[open].result = result;
            setns_events[open].returned = true;
        } else if (!strcmp(event, "sid_context")) {
            char context[96];
            unsigned int sid;
            long result;
            if (!parse_uint_field(data, "sid=", &sid) || sid != 29 ||
                !parse_result(data, &result) || result ||
                !parse_context(data, context))
                goto fail;
            if (!sid29_count)
                strcpy(sid29_context, context);
            else if (strcmp(sid29_context, context))
                sid29_conflict = true;
            sid29_count++;
        } else if (!strcmp(event, "sidtab_context")) {
            unsigned int user, role, type, len, sid;
            long result;
            if (!parse_uint_field(data, "user=", &user) ||
                !parse_uint_field(data, "role=", &role) ||
                !parse_uint_field(data, "type=", &type) ||
                !parse_uint_field(data, "len=", &len) ||
                !parse_uint_field(data, "sid=", &sid) ||
                (sid != 29 && sid != 618) ||
                !parse_result(data, &result) || result)
                goto fail;
            struct sidtab_sample *sample = &sidtab[sid == 29 ? 0 : 1];
            if (!sample->count) {
                sample->user = user;
                sample->role = role;
                sample->type = type;
                sample->len = len;
                sample->tid = tid;
            } else {
                if (sample->user != user || sample->role != role ||
                    sample->type != type || sample->len != len)
                    sample->conflict = true;
                if (sample->tid != tid)
                    sample->tid_conflict = true;
            }
            sample->count++;
        } else if (!strcmp(event, "parent_context")) {
            char context[96];
            if (tid != 1)
                continue;
            if (!parse_context(data, context))
                goto fail;
            if (parent_context_count == 2) {
                memcpy(parent_contexts[0], parent_contexts[1], sizeof(parent_contexts[0]));
                parent_context_count--;
            }
            strcpy(parent_contexts[parent_context_count++], context);
        } else if (!strcmp(event, "parent_transition")) {
            struct transition_args query;
            if (!parse_uint_field(data, "ssid=", &query.ssid) ||
                !parse_uint_field(data, "tsid=", &query.tsid) ||
                !parse_uint_field(data, "tclass=", &query.tclass) ||
                !query.ssid || !query.tsid || !query.tclass ||
                query.tclass > 0xffff)
                goto fail;
            /* PID 1 computes the service context before forking. Other
             * init children must not be mistaken for that parent query. */
            if (tid == 1) {
                if (parent_query_count == MAX_PARENT_QUERIES) {
                    memmove(parent_queries, parent_queries + 1,
                            sizeof(parent_queries[0]) * (MAX_PARENT_QUERIES - 1));
                    parent_query_count--;
                }
                struct parent_query *entry = &parent_queries[parent_query_count++];
                memset(entry, 0, sizeof(*entry));
                entry->args = query;
                if (parent_context_count == 2) {
                    strcpy(entry->source, parent_contexts[0]);
                    strcpy(entry->target, parent_contexts[1]);
                }
                parent_context_count = 0;
            }
        } else if (!strcmp(event, "enter")) {
            char path[192];
            if (!parse_path(data, path))
                goto fail;
            if (count < MAX_ATTEMPTS) {
                struct attempt *entry = &attempts[count];
                strcpy(entry->path, path);
                entry->tid = tid;
                entry->enter_record = records;
                memcpy(entry->parent_queries, parent_queries, sizeof(parent_queries));
                entry->parent_query_count = parent_query_count;
                count++;
            }
            if (stock_init_path(path) && target_count < MAX_TARGET_ATTEMPTS) {
                struct attempt *entry = &target[target_count++];
                strcpy(entry->path, path);
                entry->tid = tid;
            }
        } else if (!strcmp(event, "exit")) {
            long result;
            if (!parse_result(data, &result))
                goto fail;
            for (int j = count - 1; j >= 0; j--) {
                struct attempt *entry = &attempts[j];
                if (entry->tid != tid || entry->returned)
                    continue;
                entry->result = result;
                entry->returned = true;
                if (entry->result < 0 && failed < 0)
                    failed = j;
                break;
            }
            for (int j = target_count - 1; j >= 0; j--) {
                struct attempt *entry = &target[j];
                if (entry->tid != tid || entry->returned)
                    continue;
                entry->result = result;
                entry->returned = true;
                if (result < 0 && target_failed < 0)
                    target_failed = j;
                break;
            }
        } else if (!strcmp(event, "main_enter")) {
            for (int j = count - 1; j >= 0; j--) {
                struct attempt *entry = &attempts[j];
                if (entry->tid != tid || entry->returned)
                    continue;
                entry->main_opens++;
                if (entry->main_opens == 1) {
                    if (!parse_path(data, entry->main_path))
                        goto fail;
                    entry->main_pending = true;
                }
                break;
            }
        } else if (!strcmp(event, "main_exit")) {
            for (int j = count - 1; j >= 0; j--) {
                struct attempt *entry = &attempts[j];
                if (entry->tid != tid || entry->returned || !entry->main_pending)
                    continue;
                if (!parse_result(data, &entry->main_result))
                    goto fail;
                entry->main_pending = false;
                entry->main_returned = true;
                break;
            }
        } else if (!strcmp(event, "creds_file")) {
            unsigned int dev;
            unsigned long long ino, magic, size;
            if (!parse_uint_field(data, "dev=", &dev) ||
                !parse_ull_field(data, "ino=", &ino) || !ino ||
                !parse_ull_field(data, "magic=", &magic) || !magic ||
                !parse_ull_field(data, "size=", &size) || !size)
                goto fail;
            for (int j = count - 1; j >= 0; j--) {
                struct attempt *entry = &attempts[j];
                if (entry->tid != tid || entry->returned)
                    continue;
                if (!entry->file_samples) {
                    entry->file_dev = dev;
                    entry->file_ino = ino;
                    entry->file_magic = magic;
                    entry->file_size = size;
                } else if (entry->file_dev != dev ||
                           entry->file_ino != ino || entry->file_magic != magic ||
                           entry->file_size != size) {
                    entry->file_conflict = true;
                }
                entry->file_samples++;
                break;
            }
        } else if (!strcmp(event, "creds_mount")) {
            unsigned int id, ns;
            bool valid = parse_uint_field(data, "id=", &id) && id &&
                         parse_uint_field(data, "ns=", &ns) && ns;
            for (int j = count - 1; j >= 0; j--) {
                struct attempt *entry = &attempts[j];
                if (entry->tid != tid || entry->returned)
                    continue;
                if (!valid)
                    entry->mount_invalid = true;
                else if (!entry->mount_samples) {
                    entry->mount_id = id;
                    entry->mount_ns = ns;
                } else if (entry->mount_id != id || entry->mount_ns != ns) {
                    entry->mount_conflict = true;
                }
                entry->mount_samples++;
                break;
            }
        } else if (!strcmp(event, "kernel_transition")) {
            struct transition_args query;
            if (!parse_uint_field(data, "ssid=", &query.ssid) ||
                !parse_uint_field(data, "tsid=", &query.tsid) ||
                !parse_uint_field(data, "tclass=", &query.tclass) ||
                !query.ssid || !query.tsid || !query.tclass ||
                query.tclass > 0xffff)
                goto fail;
            for (int j = count - 1; j >= 0; j--) {
                struct attempt *entry = &attempts[j];
                if (entry->tid != tid || entry->returned)
                    continue;
                if (!entry->kernel_transition_count)
                    entry->kernel_transition = query;
                entry->kernel_transition_count++;
                break;
            }
        } else if (!strcmp(event, "avc_args")) {
            for (int j = count - 1; j >= 0; j--) {
                struct attempt *entry = &attempts[j];
                if (entry->tid != tid || entry->returned)
                    continue;
                if (entry->avc_call_count == MAX_AVC_CALLS) {
                    entry->avc_overflow = true;
                    break;
                }
                struct avc_call *call = &entry->avc_calls[entry->avc_call_count++];
                if (!parse_uint_field(data, "ssid=", &call->ssid) ||
                    !parse_uint_field(data, "tsid=", &call->tsid) ||
                    !parse_uint_field(data, "tclass=", &call->tclass) ||
                    !parse_uint_field(data, "requested=", &call->requested) ||
                    !call->ssid || !call->tsid ||
                    !call->tclass || call->tclass > 0xffff || !call->requested)
                    goto fail;
                break;
            }
        } else if (!strcmp(event, "creds_result") ||
                   !strcmp(event, "selinux_result") ||
                   !strcmp(event, "transition_result") ||
                   !strcmp(event, "nnp_result") ||
                   !strcmp(event, "avc_result") ||
                   !strcmp(event, "check_result") ||
                   !strcmp(event, "file_creds_result")) {
            long result;
            if (!parse_result(data, &result))
                goto fail;
            for (int j = count - 1; j >= 0; j--) {
                struct attempt *entry = &attempts[j];
                struct stage_result *stage;
                if (entry->tid != tid || entry->returned)
                    continue;
                stage = !strcmp(event, "creds_result") ? &entry->creds :
                        !strcmp(event, "selinux_result") ? &entry->selinux :
                        !strcmp(event, "transition_result") ? &entry->transition :
                        !strcmp(event, "nnp_result") ? &entry->nnp :
                        !strcmp(event, "avc_result") ? &entry->avc :
                        !strcmp(event, "check_result") ? &entry->check :
                        &entry->file_creds;
                if (!stage->count)
                    stage->first_result = result;
                stage->count++;
                if (result < 0)
                    stage->first_result = result;
                if (!strcmp(event, "avc_result")) {
                    bool paired = false;
                    for (int k = (int)entry->avc_call_count - 1; k >= 0; k--) {
                        if (entry->avc_calls[k].returned)
                            continue;
                        entry->avc_calls[k].result = result;
                        entry->avc_calls[k].returned = true;
                        paired = true;
                        break;
                    }
                    if (!paired)
                        entry->avc_unpaired = true;
                }
                break;
            }
        } else if (!strcmp(event, "interpreter_enter")) {
            for (int j = count - 1; j >= 0; j--) {
                struct attempt *entry = &attempts[j];
                if (entry->tid != tid || entry->returned)
                    continue;
                entry->interpreter_opens++;
                if (entry->interpreter_opens == 1) {
                    if (!parse_path(data, entry->interpreter))
                        goto fail;
                    entry->interpreter_pending = true;
                }
                break;
            }
            for (int j = target_count - 1; j >= 0; j--) {
                struct attempt *entry = &target[j];
                if (entry->tid != tid || entry->returned)
                    continue;
                entry->interpreter_opens++;
                if (entry->interpreter_opens == 1) {
                    if (!parse_path(data, entry->interpreter))
                        goto fail;
                    entry->interpreter_pending = true;
                }
                break;
            }
        } else if (!strcmp(event, "interpreter_exit")) {
            for (int j = count - 1; j >= 0; j--) {
                struct attempt *entry = &attempts[j];
                if (entry->tid != tid || entry->returned || !entry->interpreter_pending)
                    continue;
                if (!parse_result(data, &entry->interpreter_result))
                    goto fail;
                entry->interpreter_pending = false;
                entry->interpreter_returned = true;
                break;
            }
            for (int j = target_count - 1; j >= 0; j--) {
                struct attempt *entry = &target[j];
                if (entry->tid != tid || entry->returned || !entry->interpreter_pending)
                    continue;
                if (!parse_result(data, &entry->interpreter_result))
                    goto fail;
                entry->interpreter_pending = false;
                entry->interpreter_returned = true;
                break;
            }
        } else {
            goto fail;
        }
    }
    if (ferror(trace) || headers != 1 || present != written || records != present)
        goto fail;
    snprintf(report, sizeof(report), "trace intact records=%u init_execs=%d", records, count);
    trace_log(report);
    for (unsigned int i = 0; i < sizeof(sidtab) / sizeof(sidtab[0]); i++) {
        const struct sidtab_sample *sample = &sidtab[i];
        bool valid = sample->count && !sample->conflict && !sample->len &&
                     sample->user && sample->role && sample->type;
        bool single_tid = sample->count && !sample->tid_conflict;
        snprintf(report, sizeof(report),
                 "SID %u sidtab count=%u user=%u role=%u type=%u len=%u consistent=%d tid=%d single_tid=%d first_failed_tid_match=%d",
                 sample->sid, sample->count, valid ? sample->user : 0,
                 valid ? sample->role : 0, valid ? sample->type : 0,
                 sample->count ? sample->len : 0, !sample->conflict,
                 single_tid ? sample->tid : 0, single_tid,
                 failed >= 0 && single_tid && sample->tid == attempts[failed].tid);
        trace_log(report);
    }
    snprintf(report, sizeof(report),
             "SID 29 conversion count=%u context=%s consistent=%d",
             sid29_count,
             sid29_count && !sid29_conflict ? sid29_context : "unavailable",
             !sid29_conflict);
    trace_log(report);
    if (failed < 0) {
        trace_log("no failed init exec in capture window");
    } else {
        struct attempt *entry = &attempts[failed];
        snprintf(report, sizeof(report), "first failed init exec tid=%d path=%s ret=%ld",
                 entry->tid, entry->path, entry->result);
        trace_log(report);
        unsigned int matching_setns = 0;
        long first_setns_result = 0;
        unsigned int first_setns_fd = 0, first_setns_type = 0;
        unsigned int first_ns_before = 0, first_ns_after = 0, first_switch_count = 0;
        unsigned int first_switch_seen = 0;
        bool mount_switch = false;
        for (unsigned int i = 0; i < setns_count; i++) {
            if (setns_events[i].tid != entry->tid ||
                setns_events[i].record >= entry->enter_record ||
                !setns_events[i].returned)
                continue;
            if (!matching_setns) {
                first_setns_result = setns_events[i].result;
                first_setns_fd = setns_events[i].fd;
                first_setns_type = setns_events[i].nstype;
                first_ns_before = setns_events[i].before;
                first_ns_after = setns_events[i].after;
                first_switch_count = setns_events[i].switch_count;
                first_switch_seen = setns_events[i].switch_seen;
            }
            if (!setns_events[i].result && setns_events[i].nstype == CLONE_NEWNS)
                mount_switch = true;
            matching_setns++;
        }
        snprintf(report, sizeof(report),
                 "first failed init pre-exec setns calls=%u first_fd=%u first_nstype=0x%x first_result=%ld mount_switch=%d",
                 matching_setns, first_setns_fd, first_setns_type,
                 first_setns_result, mount_switch);
        trace_log(report);
        snprintf(report, sizeof(report),
                 "first failed init namespace before=%u after=%u switch_count=%u switch_seen=%u available=%d changed=%d",
                 first_ns_before, first_ns_after, first_switch_count, first_switch_seen,
                 matching_setns && !first_setns_result && first_switch_count == 1 &&
                 first_ns_before && first_ns_after,
                 matching_setns && !first_setns_result && first_switch_count == 1 && first_ns_before &&
                 first_ns_after && first_ns_before != first_ns_after);
        trace_log(report);
        snprintf(report, sizeof(report),
                 "first failed init executable identity samples=%u consistent=%d dev=0x%x ino=%llu fs_magic=0x%llx size=%llu",
                 entry->file_samples, !entry->file_conflict,
                 entry->file_samples && !entry->file_conflict ? entry->file_dev : 0,
                 entry->file_samples && !entry->file_conflict ? entry->file_ino : 0ULL,
                 entry->file_samples && !entry->file_conflict ? entry->file_magic : 0ULL,
                 entry->file_samples && !entry->file_conflict ? entry->file_size : 0ULL);
        trace_log(report);
        bool mount_available = entry->mount_samples && !entry->mount_conflict &&
                               !entry->mount_invalid && entry->mount_id && entry->mount_ns;
        snprintf(report, sizeof(report),
                 "first failed init executable mount samples=%u available=%d id=%u namespace=%u",
                 entry->mount_samples, mount_available,
                 mount_available ? entry->mount_id : 0,
                 mount_available ? entry->mount_ns : 0);
        trace_log(report);
        snprintf(report, sizeof(report),
                 "first failed init default transition count=%u ssid=%u tsid=%u tclass=%u paired=%d",
                 entry->kernel_transition_count,
                 entry->kernel_transition.ssid, entry->kernel_transition.tsid,
                 entry->kernel_transition.tclass,
                 entry->kernel_transition_count == 1 && entry->transition.count == 1);
        trace_log(report);
        snprintf(report, sizeof(report),
                 "first failed init preceding PID1 transition queries=%u (newest last; service association unproven)",
                 entry->parent_query_count);
        trace_log(report);
        for (unsigned int i = 0; i < entry->parent_query_count; i++) {
            const struct parent_query *query = &entry->parent_queries[i];
            snprintf(report, sizeof(report),
                     "first failed init preceding PID1 query %u ssid=%u tsid=%u tclass=%u",
                     i + 1, query->args.ssid, query->args.tsid, query->args.tclass);
            trace_log(report);
            snprintf(report, sizeof(report),
                     "first failed init preceding PID1 context %u source=%s target=%s",
                     i + 1, query->source[0] ? query->source : "unavailable",
                     query->target[0] ? query->target : "unavailable");
            trace_log(report);
        }
        if (entry->main_returned) {
            if (entry->main_result >= -4095 && entry->main_result < 0)
                snprintf(report, sizeof(report), "first failed init executable open path=%s errno=%ld",
                         entry->main_path, entry->main_result);
            else
                snprintf(report, sizeof(report), "first failed init executable open path=%s result=%s",
                         entry->main_path, entry->main_result ? "bprm" : "null");
        } else {
            snprintf(report, sizeof(report), "first failed init executable open count=%u complete=%d",
                     entry->main_opens, entry->main_returned);
        }
        trace_log(report);
        snprintf(report, sizeof(report),
                 "first failed init security returns creds_for_exec=%u/%ld check=%u/%ld creds_from_file=%u/%ld",
                 entry->creds.count, entry->creds.first_result,
                 entry->check.count, entry->check.first_result,
                 entry->file_creds.count, entry->file_creds.first_result);
        trace_log(report);
        snprintf(report, sizeof(report),
                 "first failed init SELinux returns hook=%u/%ld transition=%u/%ld nnp_nosuid=%u/%ld avc=%u/%ld",
                 entry->selinux.count, entry->selinux.first_result,
                 entry->transition.count, entry->transition.first_result,
                 entry->nnp.count, entry->nnp.first_result,
                 entry->avc.count, entry->avc.first_result);
        trace_log(report);
        bool avc_complete = entry->avc_call_count > 0 &&
                            !entry->avc_overflow && !entry->avc_unpaired &&
                            entry->avc_call_count == entry->avc.count;
        for (unsigned int i = 0; i < entry->avc_call_count; i++)
            avc_complete = avc_complete && entry->avc_calls[i].returned;
        snprintf(report, sizeof(report),
                 "first failed init AVC calls=%u complete=%d overflow=%d",
                 entry->avc_call_count, avc_complete, entry->avc_overflow);
        trace_log(report);
        if (avc_complete) {
            for (unsigned int i = 0; i < entry->avc_call_count; i++) {
                const struct avc_call *call = &entry->avc_calls[i];
                snprintf(report, sizeof(report),
                         "first failed init AVC %u ssid=%u tsid=%u tclass=%u requested=0x%08x result=%ld",
                         i + 1, call->ssid, call->tsid, call->tclass,
                         call->requested, call->result);
                trace_log(report);
            }
        }
        if (entry->interpreter_opens == 1 && entry->interpreter_returned) {
            if (entry->interpreter_result >= -4095 && entry->interpreter_result < 0)
                snprintf(report, sizeof(report), "first failed init interpreter open path=%s errno=%ld",
                         entry->interpreter, entry->interpreter_result);
            else
                snprintf(report, sizeof(report), "first failed init interpreter open path=%s result=%s",
                         entry->interpreter, entry->interpreter_result ? "file" : "null");
        } else {
            snprintf(report, sizeof(report), "first failed init interpreter open count=%u complete=%d",
                     entry->interpreter_opens, entry->interpreter_returned);
        }
        trace_log(report);
    }
    if (target_failed >= 0) {
        struct attempt *entry = &target[target_failed];
        snprintf(report, sizeof(report), "first failed stock-init exec tid=%d path=%s ret=%ld",
                 entry->tid, entry->path, entry->result);
        trace_log(report);
        if (entry->interpreter_opens == 1 && entry->interpreter_returned) {
            if (entry->interpreter_result >= -4095 && entry->interpreter_result < 0)
                snprintf(report, sizeof(report), "stock-init interpreter open path=%s errno=%ld",
                         entry->interpreter, entry->interpreter_result);
            else
                snprintf(report, sizeof(report), "stock-init interpreter open path=%s result=%s",
                         entry->interpreter, entry->interpreter_result ? "file" : "null");
        } else {
            snprintf(report, sizeof(report), "stock-init interpreter open count=%u complete=%d",
                     entry->interpreter_opens, entry->interpreter_returned);
        }
        trace_log(report);
    } else {
        trace_log("no failed stock-init exec in capture window");
    }
    return true;
fail:
    return false;
}

#ifdef FRAME_CAPTURE
bool valid_frame_map(const char *map);
void collect_frame(const char *map, void (*emit)(const char *));
static const char *frame_irq;
#endif

static bool export_trace(bool *intact)
{
    char domain[64] = { 0 }, enforce;
    char report[160];
    struct statfs mount_state;
    bool pid1_root = false;
    *intact = false;
    int fd = open("/proc/self/attr/current", O_RDONLY | O_CLOEXEC);
    if (fd < 0 || read(fd, domain, sizeof(domain) - 1) < 0) {
        if (fd >= 0) close(fd);
        trace_log("enforcing-context check unavailable");
        return false;
    }
    close(fd);
    if (strcmp(domain, "u:r:init:s0")) {
        trace_log("collector did not enter init context");
        return false;
    }
    /* Stock init can move its RAM root after this collector forks. The saved
     * pre-chroot path then disappears, but PID 1's current root stays visible
     * through procfs. Both paths must point to enforcing selinuxfs. */
    fd = open(SELINUX_ENFORCE, O_RDONLY | O_CLOEXEC | O_NOFOLLOW);
    if (fd < 0 && errno == ENOENT) {
        fd = open(PID1_SELINUX_ENFORCE, O_RDONLY | O_CLOEXEC | O_NOFOLLOW);
        pid1_root = fd >= 0;
    }
    if (fd < 0) {
        snprintf(report, sizeof(report), "private SELinux enforcing path unavailable errno=%d", errno);
        trace_log(report);
        return false;
    }
    if (fstatfs(fd, &mount_state) < 0 || fs_type(&mount_state) != SELINUX_MAGIC ||
        read(fd, &enforce, 1) != 1 || enforce != '1') {
        close(fd);
        trace_log("private SELinux enforcing check failed");
        return false;
    }
    close(fd);
    if (pid1_root)
        trace_log("SELinux enforcing verified via PID1 root");
#ifdef VND_MANAGER_GATE
    if (release_graphics()) {
        trace_log("Binder gate readiness acknowledged");
        struct timespec window = { .tv_sec = 12 };
        while (nanosleep(&window, &window) && errno == EINTR) {}
    } else {
        trace_log("Binder gate missing registration or readiness acknowledgement");
    }
#endif
    fd = open(INSTANCE "/tracing_on", O_WRONLY | O_CLOEXEC);
    if (fd < 0 || write(fd, "0\n", 2) != 2) {
        if (fd >= 0) close(fd);
        trace_log("trace stop failed");
        return false;
    }
    close(fd);
    /* Freeze both rings before exporting either one. Startup has priority. */
    const char *controls[] = { BINDER_INSTANCE "/tracing_on", RETRY_INSTANCE "/tracing_on" };
    const char *traces[] = { BINDER_INSTANCE "/trace", RETRY_INSTANCE "/trace" };
    bool stopped[2];
    for (int i = 0; i < 2; i++) {
        fd = open(controls[i], O_WRONLY | O_CLOEXEC);
        stopped[i] = fd >= 0 && write(fd, "0\n", 2) == 2;
        if (fd >= 0) close(fd);
    }
#ifdef FRAME_CAPTURE
    collect_frame(frame_irq, trace_log);
#endif
    FILE *profile = fopen("/grizzly-composer/tracefs/kprobe_profile", "r");
    bool profile_ok = profile && binder_profile(profile);
    if (profile) fclose(profile);
    trace_log(profile_ok ? "Binder profile intact" : "Binder profile incomplete");
    for (int i = 0; i < 2; i++) {
        FILE *source = stopped[i] ? fopen(traces[i], "r") : NULL;
        if (!source) {
            trace_log(i ? "BinderRetry unavailable complete=0" : "Binder unavailable complete=0");
            continue;
        }
        collect_binder_trace(source, profile_ok, i ? BINDER_RETRIES : BINDER_STARTUP);
        fclose(source);
    }
    fd = open(FATAL_INSTANCE "/tracing_on", O_WRONLY | O_CLOEXEC);
    if (fd < 0 || write(fd, "0\n", 2) != 2) {
        if (fd >= 0) close(fd);
        trace_log("fatal trace stop failed");
    } else {
        close(fd);
        read_fatal_trace();
    }
    fd = open(EGL_INSTANCE "/tracing_on", O_WRONLY | O_CLOEXEC);
    if (fd < 0 || write(fd, "0\n", 2) != 2) {
        if (fd >= 0) close(fd);
        trace_log("EGL log trace stop failed");
    } else {
        close(fd);
        read_egl_trace();
    }
    FILE *trace = fopen(INSTANCE "/trace", "r");
    *intact = trace && capture(trace);
    if (trace)
        fclose(trace);
    if (!*intact)
        trace_log("trace capture lost events or could not parse init exec");
    /* The bounded read-only probes still report useful evidence when trace
     * events are missing, provided the context and enforcing guards passed. */
    return true;
}

/* AOSP init opens both mount namespace fds before starting vendor_init. The
 * collector remains outside the chroot, so it can find the one held by PID 1
 * that differs from PID 1's bootstrap namespace. A child performs all later
 * checks and dies before the independent return timer. No mount is changed. */
static bool read_ns_name(const char *path, char *name, size_t length)
{
    ssize_t size = readlink(path, name, length - 1);
    if (size < 0)
        return false;
    if (size < 7 || size >= (ssize_t)length - 1) {
        errno = EINVAL;
        return false;
    }
    name[size] = '\0';
    if (strncmp(name, "mnt:[", 5) || name[size - 1] != ']') {
        errno = EINVAL;
        return false;
    }
    for (ssize_t i = 5; i < size - 1; i++)
        if (!isdigit((unsigned char)name[i])) {
            errno = EINVAL;
            return false;
        }
    return true;
}

static int find_default_ns(void)
{
    char bootstrap[64], inner[64], candidate[64] = { 0 }, name[64], path[96];
    char report[160];
    struct dirent *entry;
    int selected = -1;
    unsigned int inspected = 0, namespace_fds = 0, other_fds = 0;
    unsigned int read_errors = 0, alternates = 0;
    DIR *fds;

    if (!read_ns_name("/proc/1/ns/mnt", bootstrap, sizeof(bootstrap))) {
        snprintf(report, sizeof(report), "default-ns pid1 current unreadable errno=%d", errno);
        trace_log(report);
        return -1;
    }
    if (!read_ns_name(RAM_ROOT "/proc/1/ns/mnt", inner, sizeof(inner))) {
        snprintf(report, sizeof(report), "default-ns private proc unreadable errno=%d", errno);
        trace_log(report);
    } else if (strcmp(bootstrap, inner)) {
        trace_log("default-ns pid1 current differs across proc views");
        return -1;
    }
    fds = opendir("/proc/1/fd");
    if (!fds) {
        snprintf(report, sizeof(report), "default-ns pid1 fd directory unavailable errno=%d", errno);
        trace_log(report);
        return -1;
    }
    while ((entry = readdir(fds))) {
        const char *digit = entry->d_name;
        if (!*digit)
            continue;
        while (isdigit((unsigned char)*digit))
            digit++;
        if (*digit)
            continue;
        if (++inspected > 4096) {
            trace_log("default-ns pid1 fd scan exceeded bound");
            if (selected >= 0) close(selected);
            selected = -1;
            break;
        }
        if (snprintf(path, sizeof(path), "/proc/1/fd/%s", entry->d_name) >=
            (int)sizeof(path)) {
            read_errors++;
            continue;
        }
        errno = 0;
        if (!read_ns_name(path, name, sizeof(name))) {
            if (errno == EINVAL)
                other_fds++;
            else
                read_errors++;
            continue;
        }
        namespace_fds++;
        if (!strcmp(name, bootstrap))
            continue;
        alternates++;
        if (candidate[0] && strcmp(candidate, name)) {
            trace_log("default-ns multiple distinct alternate mount namespaces");
            if (selected >= 0) close(selected);
            selected = -1;
            break;
        }
        if (selected < 0) {
            selected = open(path, O_RDONLY | O_CLOEXEC);
            if (selected < 0) {
                snprintf(report, sizeof(report), "default-ns alternate fd open failed errno=%d", errno);
                trace_log(report);
                break;
            }
            strcpy(candidate, name);
        }
    }
    closedir(fds);
    snprintf(report, sizeof(report),
             "default-ns fd scan inspected=%u namespace=%u other=%u errors=%u alternate=%u selected=%d",
             inspected, namespace_fds, other_fds, read_errors, alternates, selected >= 0);
    trace_log(report);
    if (selected < 0 && inspected <= 4096 && namespace_fds == 2 &&
        alternates == 0 && read_errors == 0 && inspected == namespace_fds + other_fds)
        return PID1_CURRENT_ONLY;
    return selected;
}


static void report_path(const char *label, const char *path)
{
    char report[320];
    struct stat st;
    int result = stat(path, &st), failure = result < 0 ? errno : 0;
    snprintf(report, sizeof(report), "default-ns %s stat=%d errno=%d dev=%llu ino=%llu",
             label, result, failure, result < 0 ? 0ULL : (unsigned long long)st.st_dev,
             result < 0 ? 0ULL : (unsigned long long)st.st_ino);
    trace_log(report);
}

/* Snapshot at export time only. PID 1's current domain cannot prove
 * which source SID an earlier child exec used. */
static void report_attr(const char *path)
{
    char context[80], report[160];
    int fd = open(path, O_RDONLY | O_CLOEXEC | O_NOFOLLOW);
    if (fd < 0) {
        snprintf(report, sizeof(report), "default-ns pid1-current-scontext open=errno%d", errno);
    } else {
        ssize_t length;
        do {
            length = read(fd, context, sizeof(context));
        } while (length < 0 && errno == EINTR);
        int failure = errno;
        close(fd);
        if (length < 0) {
            snprintf(report, sizeof(report), "default-ns pid1-current-scontext read=errno%d", failure);
        } else {
            const char *source = "unknown";
            if (length > 0 && (size_t)length < sizeof(context)) {
                if (!context[length - 1] || context[length - 1] == '\n')
                    length--;
                context[length] = 0;
                if (!memchr(context, 0, length) &&
                    (!strcmp(context, "u:r:init:s0") || !strcmp(context, "u:r:vendor_init:s0")))
                    source = context;
            }
            snprintf(report, sizeof(report), "default-ns pid1-current-scontext source=%s", source);
        }
    }
    trace_log(report);
}

/* Measure the exact, fixed files considered for an outer-root label repair.
 * This is passive: no bind mount, relabel, or file content read occurs here.
 * A missing or unreadable xattr is evidence to retain, not a reason to guess
 * a label from the pathname. */
static void report_context(const char *name, const char *path)
{
    char context[80], report[224];
    const char *view = !strncmp(path, PID1_ROOT "/", sizeof(PID1_ROOT)) ?
                       "properties pid1" : "default-ns";
    ssize_t length;
    int failure;

    errno = 0;
    length = lgetxattr(path, "security.selinux", context, sizeof(context) - 1);
    failure = length < 0 ? errno : 0;
    if (length > 0 && length < (ssize_t)sizeof(context)) {
        bool valid = true;
        for (ssize_t i = 0; i < length; i++) {
            unsigned char c = (unsigned char)context[i];
            if (c == '\0' && i == length - 1)
                continue;
            if (!isalnum(c) && c != ':' && c != '_') {
                valid = false;
                break;
            }
        }
        if (valid) {
            context[length - (context[length - 1] == '\0')] = '\0';
            snprintf(report, sizeof(report), "%s context %s=%s", view, name, context);
            trace_log(report);
            return;
        }
    }
    snprintf(report, sizeof(report), "%s context %s unavailable errno=%d length=%ld",
             view, name, failure, (long)length);
    trace_log(report);
}

/* A late read of the PID 1 namespace mount, not a claim about its flags at
 * the earlier exec. It can expose an unexpected remount without changing it. */
static void report_mount(const char *name, const char *path)
{
    struct statvfs flags;
    struct statfs fs;
    char report[224];

    if (statvfs(path, &flags) < 0 || statfs(path, &fs) < 0) {
        snprintf(report, sizeof(report), "default-ns mount %s unavailable errno=%d", name, errno);
    } else {
        snprintf(report, sizeof(report),
                 "default-ns mount %s erofs=%d ro=%d nosuid=%d noexec=%d",
                 name, fs_type(&fs) == EROFS_SUPER_MAGIC_V1,
                 !!(flags.f_flag & ST_RDONLY), !!(flags.f_flag & ST_NOSUID),
                 !!(flags.f_flag & ST_NOEXEC));
    }
    trace_log(report);
}

static void inspect_default_ns(void)
{
    int namespace_fd = find_default_ns();
    pid_t child;
    int status;

    /* Compare the exact paths seen in vendor_init AVCs against the original
     * RAM root and PID 1's current root. Only stat known files; do not enter
     * another process's root in the collector or touch a device register. */
    report_path("outer-linkerconfig", "/linkerconfig/ld.config.txt");
    report_path("outer-system-linkerconfig", "/system/etc/ld.config.txt");
    report_path("outer-system-libbase", "/system/lib64/libbase.so");
    report_context("outer-linkerconfig", "/linkerconfig/ld.config.txt");
    report_context("outer-system-linkerconfig", "/system/etc/ld.config.txt");
    report_context("outer-system-libbase", "/system/lib64/libbase.so");
    report_path("source-linkerconfig", RAM_ROOT "/system/etc/grizzly-composer/linkerconfig-root/ld.config.txt");
    report_path("source-system-linkerconfig", RAM_ROOT "/system/etc/grizzly-composer/ld.config.txt");
    report_path("source-system-libbase", RAM_ROOT "/system/lib64/libbase.so");
    report_context("source-linkerconfig", RAM_ROOT "/system/etc/grizzly-composer/linkerconfig-root/ld.config.txt");
    report_context("source-system-linkerconfig", RAM_ROOT "/system/etc/grizzly-composer/ld.config.txt");
    report_context("source-system-libbase", RAM_ROOT "/system/lib64/libbase.so");

    if (namespace_fd < 0 && namespace_fd != PID1_CURRENT_ONLY) {
        trace_log("default-ns fd unavailable or ambiguous");
        return;
    }
    child = fork();
    if (child == 0) {
        char name[64];
        alarm(2);
        if (namespace_fd == PID1_CURRENT_ONLY) {
            /* Join PID 1's current view and use its root so the absolute
             * subcontext alias resolves as it does for init. Child only;
             * no mounts, paths, or device state are changed. */
            int fd = open("/proc/1/ns/mnt", O_RDONLY | O_CLOEXEC);
            char report[96];
            if (fd < 0 || setns(fd, CLONE_NEWNS) < 0) {
                snprintf(report, sizeof(report), "default-ns pid1 current join failed errno=%d", errno);
                trace_log(report);
                _exit(1);
            }
            close(fd);
            if (chroot("/proc/1/root") < 0 || chdir("/") < 0) {
                snprintf(report, sizeof(report), "default-ns pid1 root chroot failed errno=%d", errno);
                trace_log(report);
                _exit(1);
            }
            trace_log("default-ns two PID1 fds match current; checking PID1 root");
            report_path("pid1-current-init", "/system/bin/init");
            report_path("pid1-current-alias", "/grizzly-composer-root/system/bin/init");
            report_path("pid1-current-bootstrap-linker", "/system/bin/bootstrap/linker64");
            report_path("pid1-current-servicemanager", "/system/bin/servicemanager");
            report_context("pid1-current-servicemanager", "/system/bin/servicemanager");
            report_mount("pid1-current-servicemanager", "/system/bin/servicemanager");
            report_path("pid1-current-runtime-linker", "/apex/com.android.runtime/bin/linker64");
            report_path("pid1-current-linkerconfig", "/linkerconfig/ld.config.txt");
            report_path("pid1-current-system-linkerconfig", "/system/etc/ld.config.txt");
            report_path("pid1-current-system-libbase", "/system/lib64/libbase.so");
            report_path("pid1-current-recovery", "/system/bin/recovery");
            _exit(0);
        }
        if (chroot(RAM_ROOT) < 0 || chdir("/") < 0) {
            trace_log("default-ns child chroot failed");
            _exit(1);
        }
        report_path("bootstrap-init", "/system/bin/init");
        report_path("bootstrap-alias", RAM_ROOT "/system/bin/init");
        report_path("bootstrap-linker", "/system/bin/bootstrap/linker64");
        if (setns(namespace_fd, CLONE_NEWNS) < 0) {
            char report[96];
            snprintf(report, sizeof(report), "default-ns setns failed errno=%d", errno);
            trace_log(report);
            _exit(1);
        }
        if (read_ns_name("/proc/self/ns/mnt", name, sizeof(name))) {
            char report[96];
            snprintf(report, sizeof(report), "default-ns entered %s", name);
            trace_log(report);
        }
        report_path("init", "/system/bin/init");
        report_path("alias", RAM_ROOT "/system/bin/init");
        report_path("bootstrap-linker", "/system/bin/bootstrap/linker64");
        report_path("runtime-linker", "/apex/com.android.runtime/bin/linker64");
        _exit(0);
    }
    if (namespace_fd >= 0)
        close(namespace_fd);
    if (child < 0) {
        trace_log("default-ns child fork failed");
        return;
    }
    if (waitpid(child, &status, 0) != child || !WIFEXITED(status) || WEXITSTATUS(status))
        trace_log("default-ns check incomplete");
}

static int export_deadline(void)
{
    struct stat st;
    if (lstat(LATE_USB_MARKER, &st) == 0)
        return S_ISREG(st.st_mode) && st.st_uid == 0 ? LATE_USB_EXPORT_DEADLINE : -1;
    return errno == ENOENT ? EXPORT_DEADLINE : -1;
}

#ifdef RETAIN_TRIAL
int retain_previous(void);
#endif

int main(int argc, char **argv)
{
#ifdef RETAIN_TRIAL
    if (argc == 2 && !strcmp(argv[1], "prior-console"))
        return retain_previous();
#endif
    struct stat st;
#ifdef TRACE_REPLAY
    if (argc == 3 && !strcmp(argv[1], "gate-replay")) {
        FILE *source = fopen(argv[2], "r");
        if (!source)
            return EXIT_FAILURE;
        bool ready = collect_binder_trace(source, true, BINDER_GATE);
        fclose(source);
        puts(ready ? "ready" : "blocked");
        return EXIT_SUCCESS;
    }
    if (argc == 3 && !strcmp(argv[1], "attr-replay")) {
        log_fd = STDOUT_FILENO;
        report_attr(argv[2]);
        return EXIT_SUCCESS;
    }
    if (argc == 3 && !strcmp(argv[1], "binder-profile")) {
        FILE *profile = fopen(argv[2], "r");
        if (!profile)
            return EXIT_FAILURE;
        puts(binder_profile(profile) ? "intact" : "incomplete");
        fclose(profile);
        return EXIT_SUCCESS;
    }
    if (argc == 3 && (!strcmp(argv[1], "egl-replay") || !strcmp(argv[1], "binder-replay") ||
                      !strcmp(argv[1], "retry-replay"))) {
        FILE *source = fopen(argv[2], "r");
        if (!source)
            return EXIT_FAILURE;
        log_fd = STDOUT_FILENO;
        if (!strcmp(argv[1], "binder-replay"))
            collect_binder_trace(source, true, BINDER_STARTUP);
        else if (!strcmp(argv[1], "retry-replay"))
            collect_binder_trace(source, true, BINDER_RETRIES);
        else
            collect_egl_trace(source);
        fclose(source);
        return EXIT_SUCCESS;
    }
    if (argc == 3 && !strcmp(argv[1], "fatal-replay")) {
        FILE *source = fopen(argv[2], "r");
        if (!source)
            return EXIT_FAILURE;
        log_fd = STDOUT_FILENO;
        collect_fatal_trace(source);
        fclose(source);
        return EXIT_SUCCESS;
    }
    if (argc == 3 && !strcmp(argv[1], "log-replay")) {
        unsigned char packet[MAX_LOGD_PACKET_BYTES + 1];
        char report[320];
        FILE *source = fopen(argv[2], "rb");
        if (!source)
            return EXIT_FAILURE;
        size_t count = fread(packet, 1, sizeof(packet), source);
        bool valid = feof(source) && count <= MAX_LOGD_PACKET_BYTES &&
                     format_logd_packet(packet, count, report);
        fclose(source);
        if (valid) {
            log_fd = STDOUT_FILENO;
            trace_log(report);
        }
        return valid ? EXIT_SUCCESS : EXIT_FAILURE;
    }
    if (argc == 3 && !strcmp(argv[1], "replay")) {
        FILE *source = fopen(argv[2], "r");
        log_fd = STDOUT_FILENO;
        bool intact = source && capture(source);
        if (source)
            fclose(source);
        return intact ? EXIT_SUCCESS : EXIT_FAILURE;
    }
#endif
#ifdef FRAME_CAPTURE
    if (argc < 3)
        return EXIT_FAILURE;
    if (!valid_frame_map(argv[--argc]))
        return EXIT_FAILURE;
#endif
    if (argc == 3 && !strcmp(argv[1], "export")) {
#ifdef FRAME_CAPTURE
        frame_irq = argv[argc];
#endif
        char *end;
        errno = 0;
        long fd = strtol(argv[2], &end, 10);
        if (errno || *end || fd < 3 || fd > INT_MAX ||
            fstat((int)fd, &st) < 0 || !S_ISCHR(st.st_mode) ||
            major(st.st_rdev) != 1 || minor(st.st_rdev) != 11)
            return EXIT_FAILURE;
        log_fd = (int)fd;
        bool intact;
        bool guarded = export_trace(&intact);
        if (guarded) {
            report_attr("/proc/1/attr/current");
            inspect_composer_binder_fds();
            collect_logd();
        }
        inspect_default_ns();
        return guarded && intact ? EXIT_SUCCESS : EXIT_FAILURE;
    }
    if (argc != 2 || strcmp(argv[1], "start") ||
        lstat(COLLECTOR, &st) < 0 || !S_ISREG(st.st_mode) || st.st_uid != 0 ||
        (st.st_mode & (S_IWGRP | S_IWOTH)))
        return EXIT_FAILURE;
    int selected_deadline = export_deadline();
    struct timespec now, deadline = { .tv_sec = selected_deadline };
    if (selected_deadline < 0 || clock_gettime(CLOCK_BOOTTIME, &now) < 0 ||
        now.tv_sec >= selected_deadline - 2)
        return EXIT_FAILURE;
    log_fd = open("/dev/kmsg", O_WRONLY | O_NOFOLLOW);
    if (log_fd < 3)
        return EXIT_FAILURE;
    pid_t child = fork();
    if (child < 0)
        return EXIT_FAILURE;
    if (child > 0)
        return EXIT_SUCCESS;
    if (setsid() < 0 || clock_nanosleep(CLOCK_BOOTTIME, TIMER_ABSTIME, &deadline, NULL)) {
        trace_log("collector deadline could not be reached");
        return EXIT_FAILURE;
    }
    static const char init_label[] = "u:object_r:init_exec:s0";
    if (lsetxattr(COLLECTOR, "security.selinux", init_label, sizeof(init_label), 0) < 0) {
        trace_log("collector transition preparation failed");
        return EXIT_FAILURE;
    }
    char fd_string[32];
    snprintf(fd_string, sizeof(fd_string), "%d", log_fd);
    char *const export_argv[] = { COLLECTOR, "export", fd_string,
#ifdef FRAME_CAPTURE
                                  argv[argc],
#endif
                                  NULL };
    execv(COLLECTOR, export_argv);
    trace_log("collector transition exec failed");
    return EXIT_FAILURE;
}
