// SPDX-License-Identifier: MIT
#define _GNU_SOURCE
#include <dirent.h>
#include <fcntl.h>
#include <limits.h>
#include <stdarg.h>
#include <stdbool.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <sys/sysmacros.h>
#include <sys/xattr.h>
#include <time.h>
#include <unistd.h>

#define COLLECTOR "/grizzly-composer/trace-collector"
#define TRACEFS "/grizzly-composer/tracefs"
#define INSTANCE TRACEFS "/instances/grizzly_composer"
#define COMPOSER "/vendor/bin/hw/android.hardware.composer.drm-hwc3-service"
#define TRACE_DEADLINE 80
#include "stock-composer-record.h"

struct commit {
    double request, returned, pending_at, signaled, irq_start, irq_end;
    struct fence fence;
    unsigned int pending;
    int cpu, fences;
    bool accepted;
};

struct thread {
    int tid, commit;
    double request;
    bool active;
};

struct irq {
    bool active, got_pending;
    int tid, commit;
    unsigned int pending;
    double entered, pending_at, signaled;
};

struct capture {
    struct commit commits[MAX_MODES];
    struct thread threads[MAX_THREADS];
    struct irq irqs[MAX_CPUS];
    int record_count, pending_count, irq_count, commit_count;
    unsigned int first_pending;
    double first_pending_at;
};

static int log_fd = -1;

static void trace_log(const char *format, ...)
{
    va_list args;
    char line[400];
    int offset, length;

    offset = snprintf(line, sizeof(line), "<6>grizzly-composer: ");
    va_start(args, format);
    length = vsnprintf(line + offset, sizeof(line) - (size_t)offset, format, args);
    va_end(args);
    if (log_fd < 0 || length < 0 || (size_t)(length + offset) >= sizeof(line) - 1)
        return;
    line[length + offset++] = '\n';
    (void)write(log_fd, line, (size_t)(length + offset));
}

static bool number(const char *value, int *result)
{
    char *end;
    long parsed = strtol(value, &end, 10);

    if (value == end || *end || parsed < 1 || parsed > INT_MAX)
        return false;
    *result = (int)parsed;
    return true;
}

static int composer_pid(void)
{
    DIR *proc = opendir("/proc");
    struct dirent *item;
    char path[64], name[sizeof(COMPOSER)];
    int pid, result = 0;

    if (!proc)
        return -1;
    while ((item = readdir(proc))) {
        if (!number(item->d_name, &pid))
            continue;
        snprintf(path, sizeof(path), "/proc/%d/cmdline", pid);
        int fd = open(path, O_RDONLY | O_CLOEXEC);
        if (fd < 0)
            continue;
        ssize_t length = read(fd, name, sizeof(name));
        close(fd);
        if (length == (ssize_t)sizeof(name) && !memcmp(name, COMPOSER, sizeof(name))) {
            if (result) {
                result = -1;
                break;
            }
            result = pid;
        }
    }
    closedir(proc);
    return result;
}

static struct thread *find_thread(struct capture *capture, int tid)
{
    for (size_t i = 0; i < MAX_THREADS; i++) {
        struct thread *thread = &capture->threads[i];
        if (thread->tid == tid)
            return thread;
        if (!thread->tid) {
            thread->tid = tid;
            return thread;
        }
    }
    return NULL;
}

static bool atomic_record(struct capture *capture, const struct record *r)
{
    struct thread *thread = find_thread(capture, r->tid);
    unsigned int flags;
    unsigned long long blob;
    int result;
    const char *field;

    if (!thread)
        return false;
    if (!strcmp(r->event, "grc_atomic")) {
        field = strstr(r->data, " flags=");
        if (!field || sscanf(field, " flags=%x", &flags) != 1)
            return false;
        thread->active = !(flags & ATOMIC_TEST_ONLY) && (flags & ATOMIC_ALLOW_MODESET);
        thread->request = r->time;
        thread->commit = -1;
    } else if (!strcmp(r->event, "grc_mode")) {
        field = strstr(r->data, " blob=");
        if (!field || sscanf(field, " blob=%llx", &blob) != 1)
            return false;
        if (thread->active && thread->commit < 0 && blob) {
            if (capture->commit_count == MAX_MODES)
                return false;
            thread->commit = capture->commit_count++;
            capture->commits[thread->commit].request = thread->request;
        }
    } else if (!strcmp(r->event, "grc_atomic_exit")) {
        field = strstr(r->data, " result=");
        if (!field || sscanf(field, " result=%d", &result) != 1)
            return false;
        if (thread->active && thread->commit >= 0) {
            struct commit *commit = &capture->commits[thread->commit];
            commit->accepted = result == 0;
            commit->returned = r->time;
        }
        thread->active = false;
    } else {
        struct fence fence;
        if (thread->active && thread->commit >= 0 && parse_fence(r->data, &fence)) {
            struct commit *commit = &capture->commits[thread->commit];
            commit->fences++;
            commit->fence = fence;
        }
    }
    return true;
}

static bool irq_record(struct capture *capture, const struct record *r, int irq_number)
{
    struct irq *irq = &capture->irqs[r->cpu];
    int number_seen;
    unsigned int value;
    const char *field;
    char name[80];

    if (!strcmp(r->event, "irq_handler_entry")) {
        if (sscanf(r->data, "irq=%d name=%79s", &number_seen, name) != 2 ||
            number_seen != irq_number || strcmp(name, DISPLAY_IRQ_NAME) || irq->active)
            return false;
        *irq = (struct irq) { .active = true, .tid = r->tid, .entered = r->time, .commit = -1 };
        capture->irq_count++;
    } else if (!strcmp(r->event, "grc_pending")) {
        field = strstr(r->data, " value=");
        if (!field || sscanf(field, " value=%x", &value) != 1)
            return false;
        if (!capture->pending_count++) {
            capture->first_pending = value;
            capture->first_pending_at = r->time;
        }
        if (irq->active && irq->tid == r->tid && !irq->got_pending) {
            irq->got_pending = true;
            irq->pending = value;
            irq->pending_at = r->time;
        }
    } else if (!strcmp(r->event, "dma_fence_signaled")) {
        struct fence fence;
        if (!irq->active || irq->tid != r->tid || !irq->got_pending ||
            !(irq->pending & FRAME_START) || !parse_fence(r->data, &fence))
            return true;
        for (int i = 0; i < capture->commit_count; i++) {
            const struct commit *commit = &capture->commits[i];
            if (commit->fences != 1 || commit->fence.context != fence.context ||
                commit->fence.sequence != fence.sequence ||
                strcmp(commit->fence.timeline, fence.timeline))
                continue;
            if (irq->commit >= 0)
                return false;
            irq->commit = i;
            irq->signaled = r->time;
        }
    } else {
        if (sscanf(r->data, "irq=%d ret=%79s", &number_seen, name) != 2 ||
            number_seen != irq_number)
            return false;
        // Capture can start while this IRQ is already in flight.
        if (!irq->active)
            return true;
        if (irq->tid != r->tid)
            return false;
        if (!strcmp(name, "handled") && irq->commit >= 0) {
            struct commit *commit = &capture->commits[irq->commit];
            commit->irq_start = irq->entered;
            commit->pending_at = irq->pending_at;
            commit->signaled = irq->signaled;
            commit->irq_end = r->time;
            commit->pending = irq->pending;
            commit->cpu = r->cpu;
        }
        irq->active = false;
    }
    return true;
}

static bool capture_trace(FILE *source, int composer, int irq_number, struct capture *capture)
{
    char line[1024];
    unsigned int present = 0, total = 0, header = 0;

    for (unsigned int line_count = 0; fgets(line, sizeof(line), source); line_count++) {
        struct record r;
        if (line_count == MAX_LINES || !strchr(line, '\n') || strstr(line, "LOST EVENTS"))
            return false;
        if (line[0] == '#') {
            if (sscanf(line, "# entries-in-buffer/entries-written: %u/%u", &present, &total) == 2)
                header++;
            continue;
        }
        if (line[0] == '\n')
            continue;
        if (!parse_record(line, &r))
            return false;
        capture->record_count++;
        if (!strcmp(r.event, "grc_pending") || !strcmp(r.event, "irq_handler_entry") ||
            !strcmp(r.event, "irq_handler_exit") || !strcmp(r.event, "dma_fence_signaled")) {
            if (!irq_record(capture, &r, irq_number))
                return false;
        } else if (!strcmp(r.event, "grc_atomic") || !strcmp(r.event, "grc_mode") ||
                   !strcmp(r.event, "grc_atomic_exit") || !strcmp(r.event, "dma_fence_init")) {
            if (composer > 0 && r.tgid == composer && r.tid > 0 && !atomic_record(capture, &r))
                return false;
        } else {
            return false;
        }
    }
    return !ferror(source) && header == 1 && present == total &&
           total == (unsigned int)capture->record_count;
}

static bool probes_complete(FILE *profile, int pending_count)
{
    const char *probes[] = { "grc_pending", "grc_atomic", "grc_atomic_exit", "grc_mode" };
    bool seen[sizeof(probes) / sizeof(*probes)] = { false };
    char line[200], name[80];
    unsigned long hits, missed;

    while (fgets(line, sizeof(line), profile)) {
        if (!strchr(line, '\n'))
            return false;
        if (sscanf(line, "%79s %lu %lu", name, &hits, &missed) != 3)
            continue;
        for (size_t i = 0; i < sizeof(probes) / sizeof(*probes); i++) {
            if (strcmp(name, probes[i]))
                continue;
            if (seen[i] || missed || (i == 0 && hits < (unsigned long)pending_count))
                return false;
            seen[i] = true;
        }
    }
    for (size_t i = 0; i < sizeof(probes) / sizeof(*probes); i++)
        if (!seen[i])
            return false;
    return !ferror(profile);
}

static void summarize(const struct capture *capture, int composer, int irq_number)
{
    int qualified = 0, ordinal = 0;
    const struct commit *joined = NULL;
    for (int i = 0; i < capture->commit_count; i++) {
        const struct commit *commit = &capture->commits[i];
        if (!commit->accepted)
            continue;
        qualified++;
        if (!joined && commit->fences == 1 && commit->signaled) {
            joined = commit;
            ordinal = qualified;
        }
    }
    trace_log("capture intact events=%d composer=%s irq_calls=%d mode_ioctls=%d pending_reads=%d",
              capture->record_count, composer > 0 ? "present" : "unconfirmed",
              capture->irq_count, qualified, capture->pending_count);
    if (capture->pending_count)
        trace_log("first existing BE pending read t=%.6f value=0x%08x",
                  capture->first_pending_at, capture->first_pending);
    if (!joined) {
        trace_log("no qualifying mode ioctl and BE frame-start fence join");
        return;
    }
    trace_log("joined mode_ordinal=%d ioctl=%.6f return=%.6f CRTC=%s context=%llu seqno=%llu",
              ordinal, joined->request, joined->returned, joined->fence.timeline,
              joined->fence.context, joined->fence.sequence);
    trace_log("same BE IRQ=%d cpu=%d enter=%.6f pending=%.6f value=0x%08x signal=%.6f exit=%.6f",
              irq_number, joined->cpu, joined->irq_start, joined->pending_at, joined->pending,
              joined->signaled, joined->irq_end);
}

static bool export_trace(int irq_number)
{
    struct capture capture = { 0 };
    char domain[64] = { 0 };
    char enforcing;
    int control = open("/proc/self/attr/current", O_RDONLY | O_CLOEXEC);
    if (control < 0)
        return false;
    ssize_t length = read(control, domain, sizeof(domain) - 1);
    close(control);
    if (length < 0 || strcmp(domain, "u:r:init:s0"))
        return false;

    control = open("/sys/fs/selinux/enforce", O_RDONLY | O_CLOEXEC);
    if (control < 0)
        return false;
    length = read(control, &enforcing, 1);
    close(control);
    if (length != 1 || enforcing != '1')
        return false;

    control = open(INSTANCE "/tracing_on", O_WRONLY | O_CLOEXEC);
    if (control < 0)
        return false;
    bool stopped = write(control, "0\n", 2) == 2;
    close(control);
    if (!stopped)
        return false;

    // Stop profile counters before reading the frozen instance.
    static const char *const events[] = { "grc_pending", "grc_atomic", "grc_atomic_exit", "grc_mode" };
    char path[140];
    for (size_t i = 0; i < sizeof(events) / sizeof(*events); i++) {
        snprintf(path, sizeof(path), INSTANCE "/events/grizzly_composer/%s/enable", events[i]);
        control = open(path, O_WRONLY | O_CLOEXEC);
        if (control < 0)
            return false;
        stopped = write(control, "0\n", 2) == 2;
        close(control);
        if (!stopped)
            return false;
    }
    const int composer = composer_pid();
    FILE *trace = fopen(INSTANCE "/trace", "r");
    FILE *profile = fopen(TRACEFS "/kprobe_profile", "r");
    bool intact = trace && profile && capture_trace(trace, composer, irq_number, &capture) &&
                  probes_complete(profile, capture.pending_count);
    if (trace)
        fclose(trace);
    if (profile)
        fclose(profile);
    if (intact)
        summarize(&capture, composer, irq_number);
    return intact;
}

int main(int argc, char **argv)
{
    int irq_number;
    struct stat st;

    if (argc < 3 || !number(argv[2], &irq_number))
        return EXIT_FAILURE;
#ifdef TRACE_REPLAY
    if (argc == 6 && !strcmp(argv[1], "replay")) {
        int composer;
        if (!number(argv[3], &composer))
            return EXIT_FAILURE;
        FILE *source = fopen(argv[4], "r"), *profile = fopen(argv[5], "r");
        struct capture capture = { 0 };
        log_fd = STDOUT_FILENO;
        if (!source || !profile || !capture_trace(source, composer, irq_number, &capture) ||
            !probes_complete(profile, capture.pending_count))
            return EXIT_FAILURE;
        summarize(&capture, composer, irq_number);
        return EXIT_SUCCESS;
    }
#endif
    if (argc == 4 && !strcmp(argv[1], "export")) {
        if (!number(argv[3], &log_fd) || fstat(log_fd, &st) < 0 || !S_ISCHR(st.st_mode) ||
            major(st.st_rdev) != 1 || minor(st.st_rdev) != 11)
            return EXIT_FAILURE;
        if (export_trace(irq_number))
            return EXIT_SUCCESS;
        trace_log("capture failed enforcing-context, trace or loss check");
        return EXIT_FAILURE;
    }
    if (argc != 3 || strcmp(argv[1], "start") ||
        lstat(COLLECTOR, &st) < 0 || !S_ISREG(st.st_mode) || st.st_uid != 0 ||
        (st.st_mode & (S_IWGRP | S_IWOTH)))
        return EXIT_FAILURE;

    struct timespec now, deadline = { .tv_sec = TRACE_DEADLINE };
    if (clock_gettime(CLOCK_BOOTTIME, &now) < 0 || now.tv_sec >= TRACE_DEADLINE - 2)
        return EXIT_FAILURE;
    log_fd = open("/dev/kmsg", O_WRONLY | O_NOFOLLOW);
    if (log_fd < 3)
        return EXIT_FAILURE;

    pid_t child = fork();
    if (child < 0)
        return EXIT_FAILURE;
    if (child > 0)
        return EXIT_SUCCESS;
    if (setsid() < 0 || clock_nanosleep(CLOCK_BOOTTIME, TIMER_ABSTIME, &deadline, NULL) != 0) {
        trace_log("collector deadline could not be reached");
        return EXIT_FAILURE;
    }

    // The exact stock policy grants kernel -> init through init_exec.
    // Label only the package's own fixed collector path and check the
    // resulting enforcing context before trying to read the trace.
    static const char init_label[] = "u:object_r:init_exec:s0";
    if (lsetxattr(COLLECTOR, "security.selinux", init_label, sizeof(init_label), 0) < 0) {
        trace_log("collector transition preparation failed");
        return EXIT_FAILURE;
    }
    char fd_string[32];
    snprintf(fd_string, sizeof(fd_string), "%d", log_fd);
    char *const export_argv[] = { COLLECTOR, "export", argv[2], fd_string, NULL };
    execv(COLLECTOR, export_argv);
    trace_log("collector transition exec failed");
    return EXIT_FAILURE;
}
