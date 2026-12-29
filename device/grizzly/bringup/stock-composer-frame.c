// SPDX-License-Identifier: MIT
/* Stock D1 only. One independent, non-overwriting mono ring includes
 * HAL worker threads, mode commits and output-0 interrupt boundaries. */
#define _GNU_SOURCE
#include <dirent.h>
#include <errno.h>
#include <fcntl.h>
#include <math.h>
#include <stdlib.h>
#include <unistd.h>
#include "stock-composer-record.h"

#define FS "/grizzly-composer/tracefs"
#define RING FS "/instances/grizzly_frame"
#define COUNT(a) (sizeof(a) / sizeof((a)[0]))

/* Each write probe sits on the caller's BL. Never retain a kernel pointer.
 * Keep enough history to select by submission order after the commit returns. */
#define SITES "ECHLDBSPAMNORTXFWGVIZ"
struct sample {
    int order, tid, irq_order;
    unsigned us, arg, bit;
    char code;
};

static int site(const char *event)
{
    if (strncmp(event, "grc_", 4) || !event[4] || event[5])
        return -1;
    const char *names = SITES, *p = strchr(names, event[4]);
    return p ? (int)(p - names) : -1;
}

/* Diagnostic observations never supply evidence to the frame join. */
struct observation {
    unsigned irq, route, invocation, us;
};

struct attempt {
    struct observation observed;
    int sender_order, sender_cpu, sender_tid;
    int tid, blobs, fences, submit_order, irq_order, signal_order;
    unsigned flags;
    double mode, submit, created, returned, enter, pending, signal, exit;
    struct fence fence;
    int cpu;
    unsigned overflow, overflow_us;
    unsigned bits;
};

#include "stock-composer-te.h"

/* Four 12-bit intervals. A mask records entry, even without a read.
 * Open stage at the boundary is independent of when the handler entered. */
enum { BE_REPEAT = 16, BE_OVERLAP = 32, BE_TIE = 64,
       BE_MISSING = 30 << 7, BE_INVALID = 31 << 7 };
enum { BE_ENTRY = 1, BE_HELPER, BE_READ, BE_ACK, BE_DISPATCH };
struct progress {
    unsigned part[4], current, tail;
    enum { BEFORE_PANEL, BEFORE_CLEAR, BEFORE_BASE, IN_WAIT, REENABLED } phase;
    unsigned stamp, cpu, boundary[4];
    bool bad;
};

struct window {
    /* Direct console only. Keep the filtered signals too, including
     * unrelated timelines, so a second signal breaks the bracket. */
    struct {
        int site, cpu, tid, order;
        unsigned us, invocation, epoch, value;
    } sends[64];
    unsigned send_count;
    struct progress progress;
    struct te_state te;
    int routes[22];
    unsigned invocations;
    struct observation edge;
    struct {
        unsigned irq, route, invocation, step;
        int tid;
        bool isr, ack;
    } be[MAX_CPUS];
    struct sample samples[1024];
    unsigned used, hits[sizeof(SITES) - 1];
    int lost;
    int pid, client, result, irq, events, calls, pending_reads;
    double start, finish, first_pending;
    unsigned first_bits, idle_closes;
    struct { int tid; char path; } callbacks[MAX_THREADS];
    struct attempt threads[MAX_THREADS], first;
    struct {
        int tid, order;
        unsigned bits, overflow, overflow_us;
        enum { ST_ENTER, ST_ISR, ST_PENDING, ST_ACK, ST_OVERFLOW, ST_SIGNAL, ST_INVALID } stage;
        double enter, pending;
    } cpu[MAX_CPUS];
};

static unsigned checkpoint(const struct window *w, unsigned flags)
{
    unsigned stage = 0;
    for (size_t i = 0; i < MAX_CPUS; ++i) {
        const typeof(w->be[0]) *b = &w->be[i];
        if (!b->irq)
            continue;
        if (!b->step)
            return BE_INVALID;
        if (stage)
            return flags | BE_OVERLAP | (21u << 7);
        stage = (b->route - 2) * 5 + b->step;
    }
    return flags | (stage << 7);
}

/* Called after a validated event. Never use these diagnostics in the join.
 * Until the final comparison is known, maintain both the entire wait and
 * the speculative tail since the most recent comparison. */
static void track(struct window *w, const struct record *r)
{
    struct progress *p = &w->progress;
    typeof(w->be[0]) *b = &w->be[r->cpu];
    const char *e = r->event;
    bool entry = !strcmp(e, "irq_handler_entry");
    bool change = entry || !strcmp(e, "irq_handler_exit");
    if (entry) {
        b->step = BE_ENTRY;
    } else if (b->irq) {
        unsigned next = !strcmp(e, "grc_I") ? BE_HELPER :
                        !strcmp(e, "grc_pending") ? BE_READ :
                        !strcmp(e, "grc_A") ? BE_ACK :
                        !strcmp(e, "gte_be") ? BE_DISPATCH : 0;
        if (next) {
            if (next != b->step + 1 && !(next == BE_DISPATCH && b->step == BE_READ))
                b->step = 0;
            else if (b->step)
                b->step = next;
            change = true;
        }
    }
    int probe = te_index(e);
    if (probe >= TE_fs_flags || !strcmp(e, "dma_fence_signaled")) {
        unsigned n = w->send_count++;
        if (n < COUNT(w->sends))
            w->sends[n] = (typeof(w->sends[0])){
                probe, r->cpu, r->tid, w->events + 1,
                (unsigned)(r->time * 1000000 + 0.5), b->invocation, w->invocations,
                probe < 0 ? 0 : w->te.sender_value};
    }
    bool waiter = w->te.tid == r->tid;
    bool panel = probe == TE_panel;
    bool clear = probe == TE_clear && waiter && w->te.phase == 1;
    bool base = probe == TE_base && waiter;
    bool compare = probe == TE_compare && waiter;
    bool enable = probe == TE_enable && w->te.output_enable && w->te.phase >= 6;
    if (!change && !panel && !clear && !base && !compare && !enable)
        return;

    unsigned us = (unsigned)(r->time * 1000000 + 0.5);
    bool tie = p->stamp && p->stamp == us && p->cpu != (unsigned)r->cpu;
    p->stamp = us;
    p->cpu = r->cpu;
    if (panel) {
        p->phase = BEFORE_CLEAR;
        p->current = 0;
        for (size_t i = 0; i < MAX_CPUS; i++)
            if (w->be[i].irq) {
                p->current |= BE_OVERLAP;
                if (!w->be[i].step)
                    p->bad = true;
            }
    }
    if (tie)
        for (size_t i = 0; i < COUNT(p->part); ++i)
            if (p->boundary[i] == us && p->part[i] != BE_MISSING)
                p->part[i] |= BE_TIE;
    if (p->phase == BEFORE_PANEL || p->phase == REENABLED)
        return;
    if (tie) {
        p->current |= BE_TIE;
        p->tail |= BE_TIE;
    }
    if (change && b->irq && !b->step)
        p->bad = true;
    if (entry) {
        unsigned bit = 1u << (b->route - 2);
        unsigned flags = checkpoint(w, 0) & BE_OVERLAP;
        p->current |= bit | flags | ((p->current & bit) ? BE_REPEAT : 0);
        p->tail |= bit | flags | ((p->tail & bit) ? BE_REPEAT : 0);
    }
    if (clear) {
        if (p->phase != BEFORE_CLEAR)
            p->bad = true;
        p->boundary[0] = us;
        p->part[0] = checkpoint(w, p->current);
        p->phase = BEFORE_BASE;
        p->current = tie ? BE_TIE : 0;
    }
    if (base) {
        p->boundary[1] = us;
        if (p->phase == BEFORE_BASE)
            p->part[1] = checkpoint(w, p->current);
        p->phase = IN_WAIT;
        p->current = tie ? BE_TIE : 0;
    }
    if (base || compare) {
        p->boundary[2] = us;
        p->part[2] = checkpoint(w, p->current);
        p->tail = tie ? BE_TIE : 0;
    }
    if (enable && p->phase == IN_WAIT) {
        p->boundary[3] = us;
        p->part[3] = checkpoint(w, p->tail);
        p->phase = REENABLED;
    }
}

/* Preserve the nine original BE bytes. Six additional bytes fit in
 * 20 base64url characters total without padding or another relay row. */
static void pack_progress(const struct window *w, struct observation q,
                          struct observation f, char out[21])
{
    static const char alphabet[] =
        "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_";
    unsigned char data[15] = {
        q.irq >> 8, q.irq, (q.route << 4) | (f.irq >> 12), f.irq >> 4,
        (f.irq << 4) | f.route, f.us >> 24, f.us >> 16, f.us >> 8, f.us
    };
    for (int i = 0; i < 4; i += 2) {
        unsigned a = w->progress.part[i], b = w->progress.part[i+1];
        if (w->progress.phase != BEFORE_PANEL && (w->progress.bad || w->te.invalid))
            a = b = BE_INVALID;
        int j = 9 + i * 3 / 2;
        data[j] = a >> 4;
        data[j+1] = (a << 4) | (b >> 8);
        data[j+2] = b;
    }
    for (int i = 0; i < 15; i += 3) {
        unsigned word = (data[i] << 16) | (data[i+1] << 8) | data[i+2];
        for (int j = 0; j < 4; ++j)
            *out++ = alphabet[(word >> (18 - 6*j)) & 63];
    }
    *out = 0;
}

static bool same(const struct fence *a, const struct fence *b)
{
    return a->context == b->context && a->sequence == b->sequence &&
           !strcmp(a->timeline, b->timeline);
}

static bool parse_map(const char *map, int *routes)
{
    size_t n = 0;
    while (*map) {
        char *end;
        long id = strtol(map, &end, 10);
        if (n == 22 || *map < '1' || *map > '9' || id < 1 || id > 65535)
            return false;
        for (size_t i = 0; i < n; ++i)
            if (routes[i] == id)
                return false;
        routes[n++] = (int)id;
        if (!*end)
            break;
        if (*end != ',' || !end[1])
            return false;
        map = end + 1;
    }
    return n >= 3;
}

bool valid_frame_map(const char *map)
{
    int routes[22];
    return parse_map(map, routes);
}

static unsigned route(const struct window *w, int irq)
{
    for (size_t i = 0; irq > 0 && i < COUNT(w->routes); ++i)
        if (w->routes[i] == irq)
            return i < 3 ? (unsigned)i + 2 : 5;
    return 0;
}

static struct observation observe(const struct window *w, const struct record *r)
{
    const typeof(w->be[0]) *b = &w->be[r->cpu];
    return (struct observation){b->irq, b->irq ? b->route : 1, b->invocation,
                               (unsigned)(r->time * 1000000 + 0.5)};
}

static bool interrupt(struct window *w, struct record *r)
{
    typeof(w->cpu[0]) *cpu = &w->cpu[r->cpu];
    typeof(w->be[0]) *b = &w->be[r->cpu];
    int irq;
    char field[80];
    if (!strcmp(r->event, "irq_handler_entry")) {
        if (cpu->enter || sscanf(r->data, "irq=%d name=%79s", &irq, field) != 2 ||
            b->irq || !route(w, irq) || strcmp(field, DISPLAY_IRQ_NAME))
            return false;
        b->irq = irq;
        b->tid = r->tid;
        b->route = route(w, irq);
        b->invocation = ++w->invocations;
        if (irq != w->irq)
            return true;
        cpu->enter = r->time;
        cpu->tid = r->tid;
        cpu->order = ++w->calls;
    } else if (!strcmp(r->event, "grc_pending")) {
        const char *value = strstr(r->data, " value=");
        w->pending_reads++;
        if (cpu->enter) {
            if (r->tid != cpu->tid || cpu->pending || !value ||
                sscanf(value, " value=%x", &cpu->bits) != 1)
                return false;
            cpu->stage = cpu->stage == ST_ISR ? ST_PENDING : ST_INVALID;
            cpu->pending = r->time;
            if (!w->first_pending && (cpu->bits & FRAME_START)) {
                w->first_pending = r->time;
                w->first_bits = cpu->bits;
            }
        }
    } else if (!strcmp(r->event, "dma_fence_signaled")) {
        struct fence f;
        if (!parse_fence(r->data, &f))
            return true;
        /* A blocking commit can signal before its userspace return. */
        for (size_t i = 0; i <= COUNT(w->threads); i++) {
            struct attempt *a = i ? &w->threads[i-1] : &w->first;
            if (a->fences != 1 || !same(&a->fence, &f))
                continue;
            if (a->observed.route)
                return false;
            a->observed = observe(w, r);
            a->sender_order = w->events + 1;
            a->sender_cpu = r->cpu;
            a->sender_tid = r->tid;
            if (cpu->tid == r->tid && cpu->pending && (cpu->bits & FRAME_START) &&
                a->created <= cpu->enter) {
                a->irq_order = cpu->order;
                a->enter = cpu->enter;
                a->cpu = r->cpu;
                a->bits = cpu->bits;
                a->pending = cpu->pending;
                cpu->stage = cpu->stage == ST_OVERFLOW ? ST_SIGNAL : ST_INVALID;
                a->signal = r->time;
                a->signal_order = w->events + 1;
            }
        }
    } else {
        if (sscanf(r->data, "irq=%d ret=%79s", &irq, field) != 2 || !route(w, irq))
            return false;
        if (b->irq != (unsigned)irq || b->tid != r->tid || strcmp(field, "handled"))
            return false;
        memset(b, 0, sizeof(*b));
        if (!cpu->enter)
            return true; /* Another registered BE leaf. */
        if (cpu->tid != r->tid)
            return false;
        for (size_t i = 0; i <= COUNT(w->threads); i++) {
            struct attempt *a = i ? &w->threads[i-1] : &w->first;
            if (a->signal && !a->exit && a->cpu == r->cpu && a->irq_order == cpu->order &&
                !strcmp(field, "handled")) {
                a->exit = r->time;
                if (cpu->stage == ST_SIGNAL) {
                    a->overflow = cpu->overflow;
                    a->overflow_us = cpu->overflow_us;
                }
            }
        }
        memset(cpu, 0, sizeof(*cpu));
    }
    return true;
}

/* The same helper also runs outside the frame IRQ. Never borrow its result.
 * w25 alone aliases other destinations. Check both route flags and saved Q. */
static bool irq_probe(struct window *w, struct record *r, char code)
{
    typeof(w->cpu[0]) *cpu = &w->cpu[r->cpu];
    if (code == 'I') {
        if (cpu->enter)
            cpu->stage = cpu->stage == ST_ENTER && cpu->tid == r->tid ? ST_ISR : ST_INVALID;
        return true;
    }
    const char *p = strstr(r->data, " word=");
    unsigned word, status, offset, one, two;
    int end = 0;
    if (!p || sscanf(p, " word=%10x status=%10x offset=%10x one=%10x two=%10x%n",
                     &word, &status, &offset, &one, &two, &end) != 5 || strcmp(p + end, "\n"))
        return false;
    if (cpu->enter) {
        cpu->stage = cpu->stage == ST_ACK && cpu->tid == r->tid && status == cpu->bits &&
                     offset == 0x80014 && !one && !two ? ST_OVERFLOW : ST_INVALID;
        cpu->overflow = word;
        cpu->overflow_us = (unsigned)(r->time * 1000000 + 0.5);
    }
    return true;
}

/* Follow either enable callback by TID across migration. A disable also
 * reaches G. V without a known caller remains visible as unattributed. */
static bool vblank(struct window *w, struct record *r, char *code)
{
    if (!r->tid) {
        /* Zero is also the free-slot sentinel. An idle close must never
         * touch a slot, even on a different CPU from the opener. */
        if (*code != 'G' || !r->idle_prefix)
            return false;
        for (size_t i = 0; i < COUNT(w->callbacks); ++i)
            if (w->callbacks[i].tid)
                return false;
        w->idle_closes++;
        return true;
    }
    int free_slot = -1;
    for (size_t i = 0; i < COUNT(w->callbacks); i++) {
        if (!w->callbacks[i].tid)
            free_slot = (int)i;
        if (w->callbacks[i].tid != r->tid)
            continue;
        if (*code == 'G')
            w->callbacks[i].tid = 0;
        else if (*code == 'V')
            *code = w->callbacks[i].path;
        else
            return false;
        return true;
    }
    if (*code == 'G' || *code == 'V')
        return true;
    if (free_slot < 0)
        return false;
    w->callbacks[free_slot].tid = r->tid;
    w->callbacks[free_slot].path = *code;
    return true;
}

/* Trace order separates events printed in the same microsecond. */
static bool candidate(const struct attempt *a)
{
    return a->mode && a->submit && !(a->flags & ATOMIC_TEST_ONLY) &&
           (a->flags & ATOMIC_ALLOW_MODESET);
}

static bool sample(struct window *w, struct record *r, char code)
{
    unsigned arg = 0, val = 0;
    int end = 0;
    if (code == 'I' || code == 'Z')
        return irq_probe(w, r, code);
    if (strchr("FWG", code))
        return vblank(w, r, &code);
    if (code != 'Q') {
        const char *p = strstr(r->data, " arg=");
        if (!p)
            return false;
        if (code == 'E' || code == 'C') {
            if (sscanf(p, " arg=%x%n", &arg, &end) != 1)
                return false;
        } else if (sscanf(p, " arg=%x val=%x%n", &arg, &val, &end) != 2) {
            return false;
        }
        if (strcmp(p + end, "\n") || arg > 0xfffff ||
            (strchr("ECH", code) && arg > 5) || (code == 'H' && val > 1))
            return false;
    } else {
        val = w->cpu[r->cpu].bits;
    }
    if (code == 'V' && (arg != 0xb6000 || val != 1 || !vblank(w, r, &code)))
        return false;
    if (code == 'A') {
        typeof(w->cpu[0]) *cpu = &w->cpu[r->cpu];
        if (cpu->enter)
            cpu->stage = cpu->stage == ST_PENDING && cpu->tid == r->tid &&
                         arg == 0x80008 && val == cpu->bits ? ST_ACK : ST_INVALID;
    }
    if (w->used == COUNT(w->samples)) {
        if (!w->lost)
            w->lost = w->events + 1;
        return true;
    }
    w->samples[w->used++] = (struct sample){
        w->events + 1, r->tid, w->cpu[r->cpu].order,
        (unsigned)(r->time * 1000000 + 0.5), arg, val & 1, code
    };
    return true;
}

/* First 20 and last 10 before the matched signal. A clipped window is
 * diagnostic only. A complete window still cannot prove hardware latch. */
static void report_ops(const struct window *w, const struct attempt *a,
                       void (*emit)(const char *), char summary[64])
{
    unsigned first = 0, prior = 0;
    int limit = a->signal_order ? a->signal_order : w->events + 1;
    while (first < w->used && w->samples[first].order < a->submit_order) {
        if (strchr("EC", w->samples[first].code))
            prior++;
        first++;
    }
    unsigned stop = first;
    while (stop < w->used && w->samples[stop].order < limit)
        stop++;
    unsigned n = stop - first;
    unsigned before[3] = {0}, during[3] = {0}, last = 0;
    char path = '-';
    const char *paths = "FWV";
    for (unsigned i = 0; i < stop; i++) {
        const struct sample *s = &w->samples[i];
        const char *at = strchr(paths, s->code);
        if (!at)
            continue;
        if (i < first) {
            before[at - paths]++;
            last = s->us;
            path = s->code;
        } else {
            during[at - paths]++;
        }
    }
    bool clipped = !a->signal_order || n > 30 || (w->lost && w->lost < limit);
    for (unsigned row = 0; row < 3; row++) {
        char line[208];
        int len = snprintf(line, sizeof(line), "frame ops%u", row);
        if (!row)
            len += snprintf(line + len, sizeof(line) - len, " prior=%u cut=%d", prior, clipped);
        for (unsigned i = row * 10; i < (row + 1) * 10 && i < n; i++) {
            const struct sample *s = &w->samples[first + i + (i >= 20 && n > 30 ? n - 30 : 0)];
            char owner = s->irq_order ? (s->irq_order == a->irq_order ? 'i' : 'x') :
                         s->tid == a->tid ? 's' : 'x';
            len += snprintf(line + len, sizeof(line) - len, " %c%c%08x%05x%u",
                            s->code, owner, s->us, s->arg, s->bit);
        }
        emit(line);
    }
    snprintf(summary, 64, " vb=%u,%u,%u/%u,%u,%u last=%c%08x",
             before[0], before[1], before[2], during[0], during[1], during[2], path, last);
}

static bool consume(struct window *w, struct record *r)
{
    const char *e = r->event, *field;
    typeof(w->be[0]) *b = &w->be[r->cpu];
    if (b->irq && b->tid != r->tid)
        return false;
    if (b->irq && !strcmp(e, "grc_I"))
        b->isr = true;
    if (b->irq && !strcmp(e, "gte_be") && b->ack &&
        b->invocation == w->edge.invocation)
        w->edge.route |= 8;
    int probe = te_index(e);
    if (probe >= 0) {
        if (!te_event(&w->te, r, probe)) {
            if (probe >= TE_pm_begin)
                return false;
            w->te.invalid = true;
        }
        return true;
    }
    if (!strcmp(e, "grc_pending")) {
        if (w->cpu[r->cpu].enter && w->cpu[r->cpu].stage != ST_ISR)
            w->te.invalid = true;
        unsigned prior = w->te.running.first;
        te_pending(&w->te, r, w->cpu[r->cpu].enter != 0);
        if (!prior && w->te.running.first) {
            w->edge = observe(w, r);
            if (b->irq && !b->isr)
                w->te.invalid = true;
        }
    }
    if (!strcmp(e, "grc_A")) {
        te_ack(&w->te, r);
        if (b->irq && b->invocation == w->edge.invocation)
            b->ack = true;
    }
    int index = site(e);
    if (index >= 0) {
        w->hits[index]++;
        return sample(w, r, e[4]);
    }
    if (!strcmp(e, "grc_pending"))
        return interrupt(w, r) && (!w->cpu[r->cpu].enter || sample(w, r, 'Q'));
    if (!strcmp(e, "irq_handler_entry") || !strcmp(e, "irq_handler_exit") ||
        !strcmp(e, "dma_fence_signaled"))
        return interrupt(w, r);
    if (!strcmp(e, "hal_init")) {
        if (w->pid || r->tid <= 0 || r->tid != r->tgid)
            return false;
        w->pid = r->tgid;
        return true;
    }
    if (!strcmp(e, "dma_fence_init") || !strcmp(e, "grc_mode")) {
        if (!w->pid || r->tgid != w->pid)
            return true;
    }
    if (!w->pid || r->tgid != w->pid || r->tid <= 0)
        return false;
    if (!strcmp(e, "client_create")) {
        if (!w->client) {
            w->client = r->tid;
            w->start = r->time;
        } else if (!w->finish && w->client == r->tid) {
            return false;
        }
        return true;
    }
    if (!strcmp(e, "client_ok") || !strcmp(e, "client_error_a") || !strcmp(e, "client_error_b")) {
        if (w->client == r->tid && !w->finish) {
            w->finish = r->time;
            w->result = !strcmp(e, "client_ok") ? 1 : !strcmp(e, "client_error_a") ? 2 : 3;
        }
        return true;
    }
    struct attempt *a = NULL;
    for (size_t i = 0; i < COUNT(w->threads); i++)
        if (!w->threads[i].tid || w->threads[i].tid == r->tid) {
            a = &w->threads[i];
            a->tid = r->tid;
            break;
        }
    if (!a)
        return false;
    if (!strcmp(e, "mode")) {
        unsigned id;
        field = strstr(r->data, " id=");
        if (a->submit || !field || sscanf(field, " id=%u", &id) != 1)
            return false;
        a->mode = id ? r->time : 0;
    } else if (!strcmp(e, "submit")) {
        field = strstr(r->data, " flags=");
        if (a->submit || !field || sscanf(field, " flags=%x", &a->flags) != 1)
            return false;
        a->submit_order = w->events + 1;
        a->submit = r->time;
    } else if (!strcmp(e, "grc_mode")) {
        if (a->submit)
            a->blobs++; /* filtered to non-null in tracefs */
    } else if (!strcmp(e, "dma_fence_init")) {
        struct fence f;
        if (a->submit && parse_fence(r->data, &f)) {
            a->fence = f;
            a->created = r->time;
            a->fences++;
        }
    } else if (!strcmp(e, "returned")) {
        int rc;
        field = strstr(r->data, " rc=");
        if (!a->submit || !field || sscanf(field, " rc=%d", &rc) != 1)
            return false;
        if (!rc && candidate(a) &&
            (!w->first.submit || a->submit_order < w->first.submit_order)) {
            a->returned = r->time;
            w->first = *a; /* Never substitute a later matching fence. */
        }
        *a = (struct attempt){ .tid = r->tid };
    } else {
        return false;
    }
    return true;
}

/* Return the first failed check. Only fixed tokens reach the recovery log.
 * A site suffix comes from the compiled table, never from the trace text. */
static const char *event_failure(const struct record *r)
{
    if (!r->tid && !strcmp(r->event, "grc_G"))
        return r->idle_prefix ? "idle-active" : "idle-format";
    int index = site(r->event);
    if (index >= 0) {
        static char token[8];
        snprintf(token, sizeof(token), "event-%c", SITES[index]);
        return token;
    }
    if (!strcmp(r->event, "grc_pending"))
        return "pending";
    if (!strcmp(r->event, "irq_handler_entry") || !strcmp(r->event, "irq_handler_exit"))
        return "interrupt";
    if (!strcmp(r->event, "dma_fence_signaled"))
        return "signal";
    return "event";
}

static const char *trace_failure(FILE *trace, FILE *profile, struct window *w)
{
    char line[1024], name[80];
    unsigned have = 0, written = 0, headers = 0, seen = 0;
    unsigned long hits, missed;
    double last = 0;
    for (unsigned n = 0; fgets(line, sizeof(line), trace); n++) {
        struct record r;
        if (n >= MAX_LINES)
            return "limit";
        if (!strchr(line, '\n'))
            return "short-line";
        if (strstr(line, "LOST EVENTS"))
            return "lost";
        if (*line == '#') {
            if (sscanf(line, "# entries-in-buffer/entries-written: %u/%u", &have, &written) == 2 &&
                ++headers != 1)
                return "header";
            continue;
        }
        if (*line == '\n')
            continue;
        if (!parse_record(line, &r))
            return "parse";
        if (!isfinite(r.time) || r.time <= 0 || r.time < last || r.time >= 120)
            return "time";
        if (!consume(w, &r))
            return event_failure(&r);
        track(w, &r);
        last = r.time;
        w->events++;
    }
    if (ferror(trace))
        return "trace-read";
    if (headers != 1)
        return "header";
    if (have != written || have != (unsigned)w->events)
        return "entries";
    if (!w->pid)
        return "hal";
    while (fgets(line, sizeof(line), profile)) {
        if (!strchr(line, '\n') || sscanf(line, "%79s", name) != 1)
            return "profile-line";
        int probe = te_index(name);
        if (probe >= 0) {
            if (!te_profile(&w->te, probe, line))
                return "profile-te";
            continue;
        }
        unsigned bit = !strcmp(name, "grc_pending") ? 1 : !strcmp(name, "grc_mode") ? 2 : 0;
        int index = site(name);
        if (index >= 0)
            bit = 4U << index;
        if (bit) {
            if (seen & bit)
                return "profile-duplicate";
            if (sscanf(line, "%*s %lu %lu", &hits, &missed) != 2)
                return "profile-fields";
            if (missed)
                return "profile-miss";
            if ((index >= 0 && hits < w->hits[index]) ||
                (bit == 1 && hits < (unsigned)w->pending_reads))
                return "profile-hits";
            seen |= bit;
        }
    }
    if (ferror(profile))
        return "profile-read";
    for (int i = 0; i < TE_COUNT; ++i)
        if (!w->te.seen[i])
            return "profile-missing";
    return seen == (4U << COUNT(w->hits)) - 1 ? NULL : "profile-missing";
}

#if !defined(FRAME_REPLAY) || defined(FRAME_DETAIL)
/* Require exactly one outer send and one inner fence call around the
 * selected signal. A tracked IRQ entering even on another CPU during
 * the call makes this conservative diagnostic inconclusive. */
static const char *sender(const struct window *w, const struct attempt *a)
{
    if (!a->sender_order)
        return "absent";
    if (w->send_count > COUNT(w->sends) || (!a->sender_tid && !a->observed.irq))
        return "unknown";
    unsigned i = 0;
    while (i < w->send_count && w->sends[i].order != a->sender_order)
        i++;
    if (i < 2 || i + 2 >= w->send_count)
        return "unknown";
    const typeof(w->sends[0]) *n = w->sends + i - 2;
    int outer = n[0].site, inner = n[1].site;
    if ((outer != TE_fs_fake && outer != TE_fs_frame && outer != TE_fs_timeout &&
         outer != TE_fs_disable && outer != TE_fs_off) ||
        (inner != TE_fs_plain && inner != TE_fs_stamp) ||
        n[2].site != -1 || n[3].site != inner + 1 || n[4].site != outer + 1)
        return "unknown";
    if ((outer == TE_fs_frame || outer == TE_fs_timeout) != (inner == TE_fs_plain))
        return "unknown";
    for (unsigned j = 0; j < 5; j++)
        if (n[j].cpu != a->sender_cpu || n[j].tid != a->sender_tid ||
            n[j].invocation != a->observed.invocation || n[j].epoch != n[2].epoch)
            return "unknown";
    /* Refuse nested or interrupted brackets, including a prior unmatched
     * entry. Pairs in the site table are call and fall-through, in order. */
    int open = -1, leaf = -1;
    for (unsigned j = 0; j < i - 2; j++) {
        int k = w->sends[j].site;
        if (k < TE_fs_fake)
            continue;
        int *slot = k >= TE_fs_plain ? &leaf : &open;
        if (slot == &open && leaf != -1)
            return "unknown";
        if ((k - TE_fs_fake) % 2 == 0) {
            if (*slot != -1)
                return "unknown";
            *slot = k;
        } else {
            if (k != *slot + 1)
                return "unknown";
            *slot = -1;
        }
    }
    return open == -1 && leaf == -1 ? te_sites[outer].name + 7 : "unknown";
}
#endif

static const char *report(FILE *trace, FILE *profile, const char *map, void (*emit)(const char *))
{
    struct window w = {0};
    for (size_t i = 0; i < COUNT(w.progress.part); ++i)
        w.progress.part[i] = BE_MISSING;
    char line[232];
    if (!trace)
        return "trace-open";
    if (!profile)
        return "profile-open";
    if (!parse_map(map, w.routes))
        return "irq";
    int irq = w.irq = w.routes[0];
    const char *failure = trace_failure(trace, profile, &w);
    if (failure)
        return failure;
    for (size_t i = 0; i < MAX_CPUS; ++i)
        if (w.be[i].irq)
            return "interrupt";
    struct attempt *a = &w.first;
    bool unique = a->blobs == 1 && a->fences == 1;
    /* An earlier in-flight modeset could still succeed. Keep the
     * diagnostic rows but withhold the first-mode match in that case. */
    for (size_t i = 0; i < COUNT(w.threads); i++)
        if (candidate(&w.threads[i]) && w.threads[i].submit_order < a->submit_order)
            unique = false;
    bool joined = unique && a->exit;
    char te[45];
    te_summary(&w.te, te);
    snprintf(line, sizeof(line), "frame client pid=%d tid=%d start=%.6f end=%.6f path=%d%s",
             w.pid, w.client, w.start, w.finish, w.result, te);
    emit(line);
    snprintf(line, sizeof(line), "frame mode tid=%d mode=%.6f submit=%.6f flags=%u returned=%.6f blobs=%d fences=%d",
             a->tid, a->mode, a->submit, a->flags, a->returned, a->blobs, a->fences);
    emit(line);
    snprintf(line, sizeof(line), "frame fence timeline=%s context=%llu seqno=%llu init=%.6f",
             a->fences == 1 ? a->fence.timeline : "none", a->fence.context, a->fence.sequence, a->created);
    emit(line);
    char ov[18] = "unknown", summary[64];
    if (joined && a->overflow_us)
        snprintf(ov, sizeof(ov), "%08x@%08x", a->overflow, a->overflow_us);
    struct observation q = w.edge, f = a->observed;
    if (strlen(te) != 44 || !w.te.snapshot.first || q.us != w.te.snapshot.first)
        q = (struct observation){0};
    if (a->fences != 1)
        f = (struct observation){0};
    /* High bits distinguish dispatch after ACK and the very same
     * invocation, even if a later entry reuses the IRQ, CPU and TID. */
    if (f.invocation && f.invocation == q.invocation)
        f.route |= 8;
    char progress[21];
    pack_progress(&w, q, f, progress);
    snprintf(line, sizeof(line), "frame irq number=%d cpu=%d enter=%.6f pending=%.6f bits=%u signal=%.6f exit=%.6f ov=%s p=%s",
             irq, a->cpu, a->enter, a->pending, a->bits, a->signal, a->exit, ov, progress);
    emit(line);
    report_ops(&w, a, emit, summary);
    char idle[24] = "";
    if (w.idle_closes)
        snprintf(idle, sizeof(idle), " idleG=%u", w.idle_closes);
    snprintf(line, sizeof(line), "frame end events=%d calls=%d reads=%d first=%.6f bits=%u joined=%d%s%s",
             w.events, w.calls, w.pending_reads, w.first_pending, w.first_bits, joined, summary, idle);
    emit(line);
/* Supplemental detail trails the summary so the frame rows stay contiguous.
 * FRAME_DETAIL exposes them to the replay tests without changing the
 * eight-row replay frames they already expect. */
#if !defined(FRAME_REPLAY) || defined(FRAME_DETAIL)
    for (unsigned i = 0; i < w.te.detail_count; ++i)
        emit(w.te.detail[i]);
    snprintf(line, sizeof(line), "FS path=%s order=%d cpu=%d tid=%d be=%u total=%u cut=%d",
             unique ? sender(&w, a) : "unknown", unique ? a->sender_order : 0,
             unique ? a->sender_cpu : 0, unique ? a->sender_tid : 0,
             unique ? f.invocation : 0, w.send_count, w.send_count > COUNT(w.sends));
    emit(line);
    for (unsigned i = 0; i < w.send_count && i < COUNT(w.sends); i++) {
        const typeof(w.sends[0]) *n = &w.sends[i];
        snprintf(line, sizeof(line), "FS %d us=%u cpu=%d tid=%d be=%u %s %x",
                 n->order, n->us, n->cpu, n->tid, n->invocation,
                 n->site < 0 ? "signal" : te_sites[n->site].name + 7, n->value);
        emit(line);
    }
    const struct te_state *t = &w.te;
    unsigned skip = t->pre_count > COUNT(t->before) ? t->pre_count - COUNT(t->before) : 0;
    unsigned end = t->post_count > COUNT(t->after) ? COUNT(t->after) : t->post_count;
    snprintf(line, sizeof(line), "PH on=%d pre=%u post=%u lost=%u/%u",
             t->on_seen, t->pre_count, t->post_count, skip, t->post_count - end);
    emit(line);
    for (unsigned i = skip; i < t->pre_count + end; i++) {
        const struct panel_note *n = i < t->pre_count ?
            &t->before[i % COUNT(t->before)] : &t->after[i - t->pre_count];
        snprintf(line, sizeof(line), "PH %u us=%u cpu=%d tid=%d %s %x", i,
                 n->us, n->cpu, n->tid, te_sites[n->site].name + 4, n->value);
        emit(line);
    }
#endif
    return NULL;
}

/* A full non-overwriting ring can discard new events without an overrun. */
static const char *stats_failure(FILE *stats)
{
    char line[160];
    unsigned seen = 0;
    while (fgets(line, sizeof(line), stats)) {
        unsigned long count;
        unsigned bit = sscanf(line, "overrun: %lu", &count) == 1 ? 1 :
                       sscanf(line, "commit overrun: %lu", &count) == 1 ? 2 :
                       sscanf(line, "dropped events: %lu", &count) == 1 ? 4 : 0;
        if (bit && (seen & bit))
            return "stats-duplicate";
        if (bit && count)
            return bit == 1 ? "overrun" : bit == 2 ? "commit-overrun" : "dropped";
        seen |= bit;
    }
    if (ferror(stats))
        return "stats-read";
    return seen == 7 ? NULL : "stats-missing";
}

#ifdef FRAME_REPLAY
static void print_line(const char *s) { puts(s); }
int main(void)
{
    FILE *profile = tmpfile();
    char line[256];
    if (!profile)
        return 1;
    while (fgets(line, sizeof(line), stdin) && strcmp(line, "--\n"))
        fputs(line, profile);
    rewind(profile);
    const char *failure = stats_failure(profile);
    rewind(profile);
    if (!failure)
        failure = report(stdin, profile, "439,440,441,442", print_line);
    if (failure)
        fprintf(stderr, "frame unavailable reason=%s\n", failure);
    return failure != NULL;
}
#else
static const char *buffer_failure(void)
{
    DIR *dir = opendir(RING "/per_cpu");
    if (!dir)
        return "cpu-open";
    const char *failure = NULL;
    unsigned seen = 0;
    for (;;) {
        errno = 0;
        struct dirent *item = readdir(dir);
        if (!item) {
            if (errno)
                failure = "cpu-read";
            break;
        }
        if (strncmp(item->d_name, "cpu", 3))
            continue;
        char path[64];
        if (++seen > MAX_CPUS || strlen(item->d_name) > 8) {
            failure = "cpu-range";
            break;
        }
        snprintf(path, sizeof(path), "%.8s/stats", item->d_name);
        int fd = openat(dirfd(dir), path, O_RDONLY | O_CLOEXEC);
        FILE *stats = fd >= 0 ? fdopen(fd, "r") : NULL;
        failure = stats ? stats_failure(stats) : "stats-open";
        if (stats) fclose(stats);
        else if (fd >= 0) close(fd);
        if (failure)
            break;
    }
    closedir(dir);
    return failure ? failure : seen ? NULL : "cpu-empty";
}

void collect_frame(const char *map, void (*emit)(const char *))
{
    int fd = open(RING "/tracing_on", O_WRONLY | O_CLOEXEC);
    const char *failure = NULL;
    if (fd < 0)
        failure = "stop-open";
    else {
        if (write(fd, "0\n", 2) != 2)
            failure = "stop-write";
        close(fd);
    }
    if (!failure)
        failure = buffer_failure();
    if (!failure) {
        FILE *trace = fopen(RING "/trace", "r");
        FILE *profile = fopen(FS "/kprobe_profile", "r");
        failure = report(trace, profile, map, emit);
        if (trace) fclose(trace);
        if (profile) fclose(profile);
    }
    if (failure) {
        char line[64];
        snprintf(line, sizeof(line), "frame unavailable reason=%s", failure);
        emit(line);
    }
}
#endif
