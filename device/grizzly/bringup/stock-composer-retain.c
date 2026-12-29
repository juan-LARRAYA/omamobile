// SPDX-License-Identifier: MIT
/* Early Composer gate. The only success path is the preceding backup rescue.
 * A second invocation of this image relays diagnostic metadata and stops. */
#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <regex.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#ifndef RETAIN_REPLAY
#include <sys/mount.h>
#include <sys/random.h>
#endif
#include <sys/stat.h>
#include <unistd.h>

#define PRIOR "/grizzly-composer/.prior"
#define BANK (2 * 1024 * 1024)
#define TAG "grizzly-retain: "
#define BOOT TAG "boot " RETAIN_TRIAL " "
#define INV "grizzly-stock-inventory: "
#define EXEC "grizzly-composer-exec: "
#define ID "[0-9a-f]{32}"
#define NUM "[0-9]{1,20}"
#define TIME "[0-9]{1,3}[.][0-9]{6}"
#define OPS "( [ECHLDBSPAMNORTXQFWV][six][0-9a-f]{13}[01]){0,10}$"
#define META "dev=" NUM " ino=" NUM " mode=0?[0-7]{4} uid=" NUM " gid=" NUM
#define NAME "(directory|property_info|properties_serial|servicemanager_prop)"
#define SERVICE "(pixel[.]graphics[.]allocator-aidl|vendor[.]hwcomposer-3)"
#define START "init: ... started service '"
#define COUNT(x) (sizeof(x) / sizeof((x)[0]))

static char console[BANK + 1];
static int output;
static bool reentry;
static const char *const rules[] = {
    "^init: [.][.][.] started service '" SERVICE "' has pid [1-9][0-9]{0,6}$",
    "^" EXEC "properties pid1 (" NAME " (" META "|stat failed errno=" NUM "|unexpected type)"
        "|context " NAME "(=u:object_r:[a-zA-Z0-9_]{1,64}:s0| unavailable errno=" NUM " length=-?[0-9]{1,4}))$",
    "^" EXEC "Binder tid=[1-9][0-9]{0,6} mono=[0-9]{1,5}[.][0-9]{6} "
        "(prop_dir " META "|prop_(stat|access|init) rc=(0|-1)"
        "|(prop_(metadata|nodes|serialized|contexts)|sm_installed) rc=[01]"
        "|sm_wait_(enter|done)|hal_publish|hal_published rc=-?[0-9]{1,10})$",
    "^" EXEC "Binder profile (intact|incomplete)$",
    "^" EXEC "Binder(Retry)? (hits=" NUM " written=" NUM " reported=" NUM "|unavailable) complete=[01]$",
    "^" EXEC "frame client pid=" NUM " tid=" NUM " start=" TIME " end=" TIME " path=[0-3]( te=([A-Za-z0-9_-]{40}|invalid|limit))?$",
    "^" EXEC "frame mode tid=" NUM " mode=" TIME " submit=" TIME " flags=" NUM
        " returned=" TIME " blobs=" NUM " fences=" NUM "$",
    "^" EXEC "frame fence timeline=(none|CRTC:[0-9]{1,10}-Out_ctrl0) context=" NUM
        " seqno=" NUM " init=" TIME "$",
    "^" EXEC "frame irq number=" NUM " cpu=" NUM " enter=" TIME " pending=" TIME
        " bits=" NUM " signal=" TIME " exit=" TIME " ov=(unknown|[0-9a-f]{8}@[0-9a-f]{8})( b=[0-9a-f]{18}| p=[A-Za-z0-9_-]{20})?$",
    "^" EXEC "frame ops0 prior=" NUM " cut=[01]" OPS,
    "^" EXEC "frame ops1" OPS,
    "^" EXEC "frame ops2" OPS,
    "^" EXEC "frame end events=" NUM " calls=" NUM " reads=" NUM " first=" TIME " bits=" NUM " joined=[01]"
        " vb=[0-9]{1,4},[0-9]{1,4},[0-9]{1,4}/[0-9]{1,4},[0-9]{1,4},[0-9]{1,4} last=[FWV-][0-9a-f]{8}( idleG=[1-9][0-9]{0,5})?$",
    "^" EXEC "frame unavailable( reason=(stop-open|stop-write|cpu-open|cpu-read|cpu-range|cpu-empty"
        "|stats-open|stats-read|stats-duplicate|stats-missing|overrun|commit-overrun|dropped"
        "|trace-open|trace-read|profile-open|profile-read|irq|limit|short-line|lost|header|entries"
        "|parse|time|hal|idle-format|idle-active|event|event-[ECHLDBSPAMNORTXFWGVIZ]|pending|interrupt|signal"
        "|profile-te|profile-line|profile-duplicate|profile-fields|profile-miss|profile-hits|profile-missing))?$",
};
enum { SERVICE_ROW, PATH_ROW, CLIENT_ROW, PROFILE_ROW, COUNT_ROW, FRAME_ROW };
static regex_t allow[COUNT(rules)], prefix, boot;
static struct {
    char *row[48];
    unsigned frame, count, bytes, pid[2], paths, labels, clients[2], counts;
    bool profile, invalid;
    uint32_t crc;
} saved;

/* CRC detects a torn relay. It is not authentication. */
static void update(const char *s)
{
    do {
        saved.crc ^= (unsigned char)*s;
        for (int i = 0; i < 8; ++i)
            saved.crc = (saved.crc >> 1) ^ ((saved.crc & 1) ? 0xedb88320u : 0);
    } while (*s++);
}

static void record(char *line, bool relay)
{
    size_t i;
    for (i = 0; i < COUNT(rules); ++i)
        if (!regexec(&allow[i], line, 0, NULL, 0))
            break;
    if (i == COUNT(rules)) {
        if (relay || !strncmp(line, EXEC "frame client ", sizeof(EXEC "frame client ") - 1) ||
            !strncmp(line, EXEC "frame unavailable", sizeof(EXEC "frame unavailable") - 1) ||
            !strncmp(line, EXEC "frame end ", sizeof(EXEC "frame end ") - 1))
            saved.invalid = true;
        return;
    }
    unsigned *mask = NULL, bit = 0;
    if (i == SERVICE_ROW) {
        unsigned n = strstr(line, "'vendor.") != NULL;
        unsigned pid = atoi(strrchr(line, ' ') + 1);
        if (saved.pid[n] || saved.pid[!n] == pid)
            saved.invalid = true;
        saved.pid[n] = pid;
    } else if (i == CLIENT_ROW) {
        unsigned pid = atoi(strstr(line, "tid=") + 4);
        if (pid != saved.pid[0] && pid != saved.pid[1]) {
            if (relay)
                saved.invalid = true;
            return;
        }
        mask = &saved.clients[pid == saved.pid[1]];
        const char *const fields[] = { " prop_stat ", " prop_dir ", " prop_access ",
                                       " prop_contexts ", " prop_init " };
        for (unsigned j = 0; j < COUNT(fields); ++j)
            if (strstr(line, fields[j]))
                bit = 1u << j;
    } else if (i == PATH_ROW) {
        mask = strstr(line, " context ") ? &saved.labels : &saved.paths;
        bit = strstr(line, " directory") ? 1 : strstr(line, " property_info") ? 2 :
              strstr(line, " properties_serial") ? 4 : 8;
    } else if (i >= FRAME_ROW) {
        /* Each accepted idle close consumed one trace event. */
        if (i - FRAME_ROW == 7) {
            const char *idle = strstr(line, " idleG=");
            if (idle) {
                unsigned long count = strtoul(idle + 7, NULL, 10);
                if (count > 131072 || count > strtoul(strstr(line, "events=") + 7, NULL, 10))
                    saved.invalid = true;
            }
        }
        /* One complete ordered summary, or an explicit capture failure. */
        if (i - FRAME_ROW == 8 && !saved.frame) {
            saved.frame = 9;
        } else if (i - FRAME_ROW != saved.frame || saved.frame >= 8 ||
                   (!saved.frame && (!saved.pid[1] ||
                    strtoul(strstr(line, "pid=") + 4, NULL, 10) != saved.pid[1]))) {
            saved.invalid = true;
        } else {
            saved.frame++;
        }
    } else if (i == PROFILE_ROW) {
        if (saved.profile)
            saved.invalid = true;
        saved.profile = true;
    } else {
        mask = &saved.counts;
        bit = strstr(line, "BinderRetry") ? 2 : 1;
    }
    if (mask) {
        if (*mask & bit)
            saved.invalid = true;
        *mask |= bit;
    }
    /* Include per-line kmsg prefix and reserve space for framing. */
    saved.bytes += strlen(line) + 80;
    if (saved.count == COUNT(saved.row) || saved.bytes > 7680 || strlen(line) > 232) {
        saved.invalid = true;
        return;
    }
    saved.row[saved.count++] = line;
    update(line);
}

static int recover(char *data, const char *current)
{
    static const char *const rescue[] = {
        INV "stock Grizzly slot B verified",
        INV "NV read-only guard complete parents=5 targets=9",
        INV "NV restricted reader acknowledged completion speed=",
        INV "NV restricted reader closed, requesting warm return",
    };
    unsigned step = 0;
    char *source = NULL, *previous = NULL, *line;
    bool framed = false, ended = false, evidence = false;
    regmatch_t match;
    saved.crc = UINT32_MAX;
    if (regcomp(&prefix, "^\\[ *[0-9]+[.][0-9]+\\]\\[ *T[0-9]+\\] ", REG_EXTENDED) ||
        regcomp(&boot, "^" BOOT ID "$", REG_EXTENDED))
        return 1;
    for (size_t i = 0; i < COUNT(rules); ++i)
        if (regcomp(&allow[i], rules[i], REG_EXTENDED))
            return 1;
    while ((line = strsep(&data, "\n"))) {
        if (strlen(line) > 1024) {
            if (strstr(line, TAG))
                return 1;
            continue;
        }
        if (regexec(&prefix, line, 1, &match, 0))
            continue;
        line += match.rm_eo;
        if (!strncmp(line, TAG, sizeof(TAG) - 1)) {
            if (!regexec(&boot, line, 0, NULL, 0)) {
                if (previous || evidence)
                    return 1;
                previous = line + sizeof(BOOT) - 1;
                if (!strcmp(previous, current))
                    return 1;
                source = previous;
                reentry = true;
            } else if (!previous || ended) {
                return 1;
            } else if (!strncmp(line, TAG "source ", sizeof(TAG "source ") - 1)) {
                if (framed || saved.count)
                    return 1;
                source = line + sizeof(TAG "source ") - 1;
                if (strlen(source) != 32 || strspn(source, "0123456789abcdef") != 32 ||
                    !strcmp(source, previous) || !strcmp(source, current))
                    return 1;
                framed = true;
                update(source);
            } else if (framed && !strncmp(line, TAG "row ", sizeof(TAG "row ") - 1)) {
                char seq[16];
                snprintf(seq, sizeof(seq), "%u ", saved.count);
                char *row = line + sizeof(TAG "row ") - 1;
                if (strncmp(row, seq, strlen(seq)))
                    return 1;
                record(row + strlen(seq), true);
            } else if (framed) {
                char end[96];
                snprintf(end, sizeof(end), TAG "end %u %08x", saved.count, ~saved.crc);
                if (strcmp(end, line))
                    return 1;
                ended = true;
            } else {
                return 1;
            }
        } else if (!strncmp(line, EXEC, sizeof(EXEC) - 1) ||
                   !strncmp(line, START, sizeof(START) - 1)) {
            evidence = true;
            if (framed)
                return 1;
            if (previous)
                record(line, false);
        } else if (!strcmp(line, rescue[0]) && step) {
            return 1;
        } else if (step < COUNT(rescue) && (step == 2 ?
                   !strncmp(line, rescue[step], strlen(rescue[step])) : !strcmp(line, rescue[step]))) {
            step++;
        }
    }
    if (!previous)
        return step == COUNT(rescue) && !evidence ? 0 : 1;
#ifdef FRAME_CAPTURE
    if (saved.frame != 8 && saved.frame != 9)
        return 1;
#endif
    if (step > 2 || saved.invalid || framed != ended || !saved.profile ||
        saved.counts != 3 || saved.labels != 15 || saved.paths != 15 ||
        saved.clients[0] != 31 || saved.clients[1] != 31)
        return 1;
    saved.crc = UINT32_MAX;
    update(source);
    if (dprintf(output, "<6>" TAG "source %s\n", source) < 0)
        return 1;
    for (unsigned i = 0; i < saved.count; ++i) {
        update(saved.row[i]);
        if (dprintf(output, "<6>" TAG "row %u %s\n", i, saved.row[i]) < 0)
            return 1;
    }
    if (dprintf(output, "<6>" TAG "end %u %08x\n", saved.count, ~saved.crc) < 0)
        return 1;
    return 2;
}

#ifdef RETAIN_REPLAY
int main(void)
{
    output = STDOUT_FILENO;
    size_t n = fread(console, 1, sizeof(console), stdin);
    if (ferror(stdin) || !n || n > BANK || memchr(console, 0, n))
        return 1;
    return recover(console, "00000000000000000000000000000000");
}
#else
int retain_previous(void)
{
    unsigned char random[16];
    char id[33];
    _Static_assert(sizeof(RETAIN_TRIAL) == 33, "use a fresh 128-bit trial tag");
    alarm(5);
    if (getppid() != 1 || getrandom(random, sizeof(random), GRND_NONBLOCK) != sizeof(random))
        return 1;
    for (unsigned i = 0; i < sizeof(random); ++i)
        snprintf(id + i * 2, 3, "%02x", random[i]);
    output = open("/dev/kmsg", O_WRONLY | O_CLOEXEC);
    if (output < 0 || dprintf(output, "<6>" BOOT "%s\n", id) < 0 ||
        mkdir(PRIOR, 0700) || mount("pstore", PRIOR, "pstore",
        MS_RDONLY | MS_NODEV | MS_NOSUID | MS_NOEXEC, NULL))
        return 1;
    int fd = open(PRIOR "/console-ramoops-0", O_RDONLY | O_CLOEXEC | O_NOFOLLOW);
    size_t used = 0;
    ssize_t n = -1;
    if (fd >= 0) {
        while ((n = read(fd, console + used, sizeof(console) - used)) > 0) {
            used += n;
            if (used > BANK)
                break;
        }
        close(fd);
    }
    if (umount(PRIOR) || n || !used || used > BANK || memchr(console, 0, used))
        return 1;
    int status = recover(console, id);
    if (reentry && status == 1)
        dprintf(output, "<6>grizzly-composer: re-entry detected, prior property trace incomplete\n");
    return status;
}
#endif
