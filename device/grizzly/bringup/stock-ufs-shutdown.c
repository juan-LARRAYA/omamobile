// SPDX-License-Identifier: MIT
// D1 trace_pipe reader. The caller supplies a private tracefs instance as cwd.
#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <poll.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <unistd.h>

static int output, profile, live, started, ended;
static unsigned leaf, sequence, rows;
static char trial[33];
static char batch[870], line[1024];
static size_t used, partial;

static int flush(const char *state)
{
    char msg[960];
    int n = snprintf(msg, sizeof(msg), "<6>UFS89 %u %s %u trial=%s %s\n",
                     ++sequence, state, rows, trial, batch);
    if (sequence > 9 || n < 0 || (size_t)n >= sizeof(msg) ||
        write(output, msg, n) != n)
        return -1;
    used = 0;
    batch[0] = 0;
    return 0;
}

// Only the named numeric fields in the private event definitions can escape.
// Omit the task prefix, kprobe location, raw symbols and device strings.
static int numeric(char *s)
{
    static const char *const keys[] = {
        "irq", "budget", "status", "enable", "pending", "handled",
        "cmd", "arg1", "arg2", "arg3", "ret", "lpcm", "id", "op", "active", "flags", NULL
    };
    for (char *p = s; *p;) {
        char *eq = strchr(p, '=');
        if (!eq) return 0;
        unsigned i = 0;
        while (keys[i] && (strlen(keys[i]) != (size_t)(eq-p) ||
               strncmp(keys[i], p, eq-p))) i++;
        if (!keys[i]) return 0;
        p = eq + 1;
        const char *digits = "0123456789";
        if (!strncmp(p, "0x", 2)) {
            p += 2;
            digits = "0123456789abcdefABCDEF";
        } else if (*p == '-') p++;
        size_t n = strspn(p, digits);
        if (!n || n > 10) return 0;
        p += n;
        if (*p && *p++ != ' ') return 0;
    }
    return 1;
}

static const char *const events[] = {
    "wl_begin", "wl_end", "power_call", "power_join", "suspend_call",
    "suspend_ret", "uic_dispatch", "uic_sent", "uic_expired",
    "uic_wait_lock", "uic_clear", "uic_cleared", "uic_read_result",
    "uic_enter", "uic_before_is", "uic_first_is", "uic_irq",
    "uic_before_ack", "uic_after_ack", "uic_lock", "uic_locked",
    "uic_present", "uic_absent", "uic_reply", "uic_exit",
    "device_off", "clk_request", "clk_transport", "clk_reply", NULL
};

// The startup probes are gone. Require each shutdown probe exactly once
// and zero missed hits through wl_end, including both boundary hits.
static int check_profile(void)
{
    char data[8192], name[80], extra;
    unsigned seen = 0, hits, missed;
    size_t len = 0;
    while (len < sizeof(data)-1) {
        ssize_t n = read(profile, data+len, sizeof(data)-1-len);
        if (n < 0) return -1;
        if (!n) break;
        len += n;
    }
    if (!len || len == sizeof(data)-1 || data[len-1] != '\n' ||
        memchr(data, 0, len)) return -1;
    data[len] = 0;
    for (char *p = strtok(data, "\n"); p; p = strtok(NULL, "\n")) {
        if (sscanf(p, "%79s %u %u %c", name, &hits, &missed, &extra) != 3 || missed)
            return -1;
        unsigned i = 0;
        while (events[i] && strcmp(events[i], name)) i++;
        if (!events[i] || (seen & (1u << i)) || (i < 2 && hits != 1)) return -1;
        seen |= 1u << i;
    }
    enum { probes = sizeof(events) / sizeof(events[0]) - 1 };
    _Static_assert(probes < 32, "profile mask exhausted");
    return seen == (1u << probes)-1 ? 0 : -1;
}

// The first parent is provisional. The host checks its mapped action,
// enabled status, command branch and exit against the raw rows.
enum kind { IRQ, ENTER, EXIT_IDLE };
struct edge { unsigned index, delta, value; enum kind kind; };
struct segment {
    unsigned counts[3], total, last, gap;
    unsigned requested, outside, unknown;
    struct edge recent[4], latest[3];
    char start;
};
static struct segment parts[3];
static unsigned sent, previous, part, stop;
// -1 means no such transition in the captured prefix. Preserve ties.
static int state_at = -1, entry_at = -1;
static int parent, closed, result, expired, idle = -2, initial;

// The parser has already decoded the incoming idle state. Charge the
// preceding interval to the previous request, including at a segment cut.
static int prior;
static void gap(struct segment *s, unsigned delta)
{
    unsigned elapsed = delta - s->last;
    if (prior == -2) s->unknown += elapsed;
    else if (prior == -1) s->outside += elapsed;
    else s->requested += elapsed;
    prior = idle;
    if (elapsed > s->gap) s->gap = elapsed;
    s->last = delta;
}

static int observe(unsigned now, const char *name, const char *body, unsigned irq)
{
    if (!started || ended) return 0;
    if (now < previous) return -1;
    previous = now;
    int target = strstr(body, "arg1=0xd0850000") != NULL;
    if (!strcmp(name, "uic_sent") && target) {
        if (sent) return -1;
        sent = now;
        initial = prior = idle;
        parts[0].start = 'S';
    }
    if (!sent || stop) return 0;
    unsigned delta = now - sent;
    struct segment *s = &parts[part];
    if (!strcmp(name, "cpu_idle") || !strcmp(name, "irq_handler_entry")) {
        enum kind k = irq ? IRQ : idle == -1 ? EXIT_IDLE : ENTER;
        if (s->total >= 999999) return -1;
        gap(s, delta);
        struct edge e = {s->total + 1, delta, irq ? irq : (unsigned)(idle + 1), k};
        s->latest[k] = s->recent[s->total++ % 4] = e;
        s->counts[k]++;
        return 0;
    }
    char boundary = 0;
    if (!strcmp(name, "gia_irq_handler_entry")) {
        if (parent) return -1;
        parent = 1;
        boundary = 'P';
    } else if (!strcmp(name, "uic_expired") && target) {
        if (expired || result) return -1;
        expired = 1;
        boundary = 'X';
    } else if (!strcmp(name, "gia_irq_handler_exit") && parent) {
        closed = 1;
    } else if (!strcmp(name, "uic_read_result") && target) {
        result = 1;
    }
    if (boundary) {
        gap(s, delta);
        if (++part >= 3) return -1;
        parts[part].last = delta;
        parts[part].start = boundary;
    }
    if ((result && closed) || !strcmp(name, "wl_end")) {
        gap(&parts[part], delta);
        stop = now;
    }
    return 0;
}

// Per segment: counts, longest quiet interval, evicted last-of-kind
// records, then the four most recent events. Offsets are us from send.
// Only numeric IRQs, idle states and ordinals leave the reader.
static int summary(char *buf, size_t size)
{
    if (!sent || !stop) return -1;
    size_t pos = 0;
#define APPEND(...) do { \
    int n = snprintf(buf + pos, size - pos, __VA_ARGS__); \
    if (n < 0 || (size_t)n >= size - pos) return -1; \
    pos += (size_t)n; \
} while (0)
    APPEND("idle=%d stop=%u", initial, stop - sent);
    for (unsigned i = 0; i <= part; i++) {
        struct segment *s = &parts[i];
        unsigned skip = s->total > 4 ? s->total - 4 : 0;
        APPEND(" %c=%u,%u,%u,%u", s->start, s->counts[IRQ], s->counts[ENTER],
               s->counts[EXIT_IDLE], s->gap);
        for (unsigned j = 0; j < 3 + s->total - skip; j++) {
            struct edge e = j < 3 ? s->latest[j] : s->recent[(skip+j-3)%4];
            if (j < 3 && (!e.index || e.index > skip)) continue;
            APPEND(";%c%u@%u:%u", "IEX"[e.kind], e.index, e.delta,
                   e.kind == ENTER ? e.value - 1 : e.value);
        }
        APPEND("/%u,%u,%u", s->requested, s->outside, s->unknown);
    }
#undef APPEND
    return 0;
}

static int record(char *s)
{
    unsigned cpu, sec, us, irq, hw;
    char name[32], clean[741], row[820];
    int offset = 0;
    char *start = strstr(s, " [");
    if (start) start++;
    if (strstr(s, "LOST EVENTS") || !start ||
        sscanf(start, "[%3u] %*s %u.%6u: %31[a-z_]: %n",
               &cpu, &sec, &us, name, &offset) != 4 || !offset)
        return -1;
    char *body = start + offset;
    if (sec > 123 || us >= 1000000) return -1;
    unsigned now = sec * 1000000 + us;
    if (!strcmp(name, "cpu_idle")) {
        unsigned state;
        int end = 0;
        if (cpu || sscanf(body, "state=%u cpu_id=0%n", &state, &end) != 1 ||
            !end || body[end]) return -1;
        if (state != ~0u && state > 255) return -1;
        idle = state == ~0u ? -1 : (int)state;
        if ((int)now < state_at) return -1;
        state_at = (int)now;
        if (idle >= 0) entry_at = state_at;
        return observe(now, name, body, 0);
    }
    if (!strcmp(name, "tracing_mark_write")) {
        if (live || strcmp(body, "grizzly89")) return -1;
        live = 1;
        snprintf(clean, sizeof(clean), "irq=%u", leaf);
        body = clean;
    } else {
        if (!strcmp(name, "wl_begin")) {
            if (!live || started) return -1;
            started = 1;
        }
        if (!started) return 0;
        if (!strcmp(name, "gia_irq_handler_entry") || !strcmp(name, "gia_irq_handler_exit")) {
            char *v = strstr(body, "virq="), *h = strstr(body, "hwirq=");
            if (!v || !h || !strstr(body, "3c272040") ||
                sscanf(v, "virq=%u", &irq) != 1 || !irq ||
                sscanf(h, "hwirq=%u", &hw) != 1 || hw != 410) return -1;
            snprintf(clean, sizeof(clean), "virq=%u", irq);
            body = clean;
        } else if (!strcmp(name, "irq_handler_entry")) {
            int end = 0;
            if (sscanf(body, "irq=%u name=%n", &irq, &end) != 1 || !end || !body[end])
                return -1;
            int ufs = !strcmp(body + end, "ufshcd");
            if (irq != leaf) {
                if (cpu || ufs || !irq || irq > 999999) return -1;
                return observe(now, name, body, irq);
            }
            if (!ufs) return -1;
            snprintf(clean, sizeof(clean), "irq=%u", irq);
            body = clean;
        } else {
            unsigned i = 0;
            while (events[i] && strcmp(events[i], name)) i++;
            if (!events[i] || *body != '(' || !(body = strchr(body, ')'))) return -1;
            body++;
            while (*body == ' ') body++;
            if (!numeric(body) || (!*body && strncmp(name, "wl_", 3))) return -1;
        }
        if (strcmp(name, "irq_handler_entry") && observe(now, name, body, 0)) return -1;
        if (!strcmp(name, "uic_sent")) {
            if ((int)now < state_at) return -1;
            int len = snprintf(clean, sizeof(clean),
                               "%s idle_state=%d state_age_us=%d entry_age_us=%d",
                               body, idle, state_at < 0 ? -1 : (int)now - state_at,
                               entry_at < 0 ? -1 : (int)now - entry_at);
            if (len < 0 || (size_t)len >= sizeof(clean)) return -1;
            body = clean;
        }
        if (!strcmp(name, "wl_end")) {
            if (ended || *body || summary(clean, sizeof(clean))) return -1;
            body = clean;
        }
    }
    int n = snprintf(row, sizeof(row), "%u.%06u/%u %s %s|", sec, us, cpu, name, body);
    if (n <= 0 || (size_t)n >= sizeof(row)) return -1;
    if (used + n >= sizeof(batch) && flush(ended ? "tail" : "data")) return -1;
    memcpy(batch + used, row, n + 1);
    used += n;
    rows++;
    if (!started) return flush("live");
    // Commit the checked boundary in the same write as the final row.
    // The restart can beat even a 2 ms wait for more pipe activity.
    if (!strcmp(name, "wl_end")) {
        if (check_profile()) return -1;
        ended = 1;
        return flush("end");
    }
    if (ended) return !strcmp(name, "gia_irq_handler_exit") ? flush("tail") : 0;
    if (!strcmp(name, "uic_expired") ||
        (!strcmp(name, "uic_sent") && strstr(body, "arg1=0xd0850000")))
        return flush("data");
    return 0;
}

static int consume(const char *buf, size_t n)
{
    for (size_t i = 0; i < n; i++) {
        if (!buf[i] || partial == sizeof(line)-1) return -1;
        if (buf[i] == '\n') {
            line[partial] = 0;
            partial = 0;
            if (record(line)) return -1;
        } else line[partial++] = buf[i];
    }
    return 0;
}

#ifndef REPLAY
static int collect(void)
{
    struct pollfd pipe = { .fd = open("trace_pipe", O_RDONLY | O_NONBLOCK), .events = POLLIN };
    profile = open("../../kprobe_profile", O_RDONLY);
    int marker = open("trace_marker", O_WRONLY);
    if (profile < 0 || pipe.fd < 0 || marker < 0 || write(marker, "grizzly89", 9) != 9) return -1;
    close(marker);
    for (;;) {
        struct timespec now;
        if (clock_gettime(CLOCK_BOOTTIME, &now) || now.tv_sec >= 123 ||
            (!live && now.tv_sec >= 120)) return -1;
        int ready = poll(&pipe, 1, ended ? 2 : 20);
        if (ready < 0 && errno == EINTR) continue;
        if (ready < 0 || (pipe.revents & (POLLERR | POLLHUP | POLLNVAL))) return -1;
        if (!ready) {
            if (ended) return partial ? -1 : 0;
            continue;
        }
        char buf[4096];
        ssize_t n = read(pipe.fd, buf, sizeof(buf));
        if (n < 0 && (errno == EAGAIN || errno == EINTR)) continue;
        if (n <= 0 || consume(buf, n)) return -1;
    }
}
#endif

static int read_trial(const char *path)
{
    char buf[33];
    int fd = open(path, O_RDONLY | O_CLOEXEC | O_NOFOLLOW | O_NONBLOCK);
    if (fd < 0) return -1;
    ssize_t n = read(fd, buf, sizeof(buf));
    close(fd);
    if (n != 32) return -1;
    buf[n] = 0;
    if (strspn(buf, "0123456789abcdef") != 32) return -1;
    memcpy(trial, buf, sizeof(trial));
    return 0;
}

int main(int argc, char **argv)
{
    if (argc != 2 || sscanf(argv[1], "%u", &leaf) != 1 || !leaf) return 1;
#ifdef REPLAY
    if (read_trial(".timer-armed")) return 1;
    profile = open("kprobe_profile", O_RDONLY);
    output = STDOUT_FILENO;
    char buf[37];
    ssize_t n;
    while ((n = read(STDIN_FILENO, buf, sizeof(buf))) > 0)
        if (consume(buf, n)) break;
    int bad = n || partial || !ended;
#else
    output = open("/dev/kmsg", O_WRONLY | O_NONBLOCK);
    if (output < 0) return 1;
    if (read_trial("/grizzly-composer/.timer-armed")) return 1;
    // Sample the kernel's existing reboot policy, never a hardware register.
    char mode[16];
    int fd = open("/sys/kernel/reboot/mode", O_RDONLY | O_CLOEXEC);
    ssize_t n = fd < 0 ? -1 : read(fd, mode, sizeof(mode));
    if (fd >= 0) close(fd);
    dprintf(output, "<6>grizzly-reset: trial=%s pre_shutdown mode=%s\n", trial,
            n < 0 ? "unknown" : n == 5 && !memcmp(mode, "warm\n", 5) ? "warm" : "other");
    int bad = collect();
#endif
    // "end" is a transport boundary only. Check the event chain separately.
    if (bad) {
        flush("incomplete");
        return 1;
    }
    return used && flush("tail");
}
