// SPDX-License-Identifier: MIT
/* Bounded D1 observations. The frame join never consumes TE state. */
#pragma once
#include <stdint.h>

#define TE_SITES(X) \
    X(on, 0) \
    X(on_end, 0) \
    X(flush, 0) \
    X(flush_ret, 1) \
    X(tail, 0) \
    X(tail_ret, 1) \
    X(tail_put, 0) \
    X(panel, 0) \
    X(outer, 1) \
    X(wait, 0) \
    X(done, 0) \
    X(put, 0) \
    X(put_end, 0) \
    X(inner, 2) \
    X(base, 2) \
    X(compare, 2) \
    X(finish, 1) \
    X(drop, 1) \
    X(enable, 5) \
    X(clear, 2) \
    X(reset, 0) \
    X(check, 0) \
    X(other, 0) \
    X(read, 0) \
    X(dispatch, 0) \
    X(be, 0) \
    X(rise, 3) \
    X(fall, 3) \
    X(select_r, 1) \
    X(select_f, 1) \
    X(call_r, 1) \
    X(ret_r, 1) \
    X(call_f, 1) \
    X(ret_f, 1) \
    X(call_v, 1) \
    X(ret_v, 1) \
    X(update, 1) \
    X(wake, 1) \
    X(add, 2) \
    X(pm_begin, 0) \
    X(pm_iso, 0) \
    X(pm_end, 1) \
    X(pm_vote, 1) \
    X(pm_get, 0) \
    X(pm_got, 1) \
    X(pm_active, 1) \
    X(pm_queue, 0) \
    X(pm_worker, 0) \
    X(ph_pre, 1) \
    X(ph_prepare, 0) \
    X(ph_pre_end, 0) \
    X(ph_power, 0) \
    X(ph_power_ret, 1) \
    X(ph_reset, 0) \
    X(ph_reset_end, 0) \
    X(ph_prepared, 0) \
    X(ph_bridge, 1) \
    X(ph_keep, 1) \
    X(ph_change, 1) \
    X(ph_disabled, 0) \
    X(ph_enable, 0) \
    X(ph_init, 1) \
    X(ph_fast, 0) \
    X(ph_result, 1) \
    X(ph_state, 1) \
    X(ph_helper, 0) \
    X(ph_return, 1) \
    X(ph_gate, 1) \
    X(fs_flags, 1) \
    X(fs_skip, 1) \
    X(fs_arm, 0) \
    X(fs_move, 0) \
    X(fs_tail, 0) \
    X(fs_test, 1) \
    X(fs_fake, 0) \
    X(fs_fake_end, 0) \
    X(fs_frame, 0) \
    X(fs_frame_end, 0) \
    X(fs_timeout, 0) \
    X(fs_timeout_end, 0) \
    X(fs_disable, 0) \
    X(fs_disable_end, 0) \
    X(fs_off, 0) \
    X(fs_off_end, 0) \
    X(fs_plain, 0) \
    X(fs_plain_end, 0) \
    X(fs_stamp, 0) \
    X(fs_stamp_end, 0)

#define TE_ENUM(n, k) TE_##n,
enum te_site { TE_SITES(TE_ENUM) TE_COUNT };
#define TE_INFO(n, k) { "gte_" #n, k },
static const struct { const char *name; int fields; } te_sites[] = { TE_SITES(TE_INFO) };

static int te_index(const char *name)
{
    for (int i = 0; i < TE_COUNT; ++i)
        if (!strcmp(name, te_sites[i].name))
            return i;
    return -1;
}

/* Snapshot activity at the actual comparison, before finish_wait,
 * so a late IRQ cannot explain a timeout. No event supplies a pointer. */
struct te_counts {
    unsigned reads, irq_reads, outside, irq_bits, outside_bits, dispatch,
             rise, fall, calls, accepted, adds, wakes, clears, enables, first;
};

/* Direct console only. Keep the latest lead-in and the first subsequent
 * events separately so neither a probe-time burst nor teardown can evict
 * the preparation sequence. The first on is a delimiter, not attribution. */
struct panel_note {
    unsigned us, value;
    int cpu, tid, site;
};

struct te_state {
    unsigned sender_value;
    struct panel_note before[16], after[32];
    unsigned pre_count, post_count;
    bool on_seen;
    unsigned hits[TE_COUNT];
    bool seen[TE_COUNT], invalid, queued, output_enable;
    int tid, phase;
    unsigned start, last, comparisons, result, flags;
    unsigned long long initial, current;
    struct te_counts running, snapshot;
    struct { int site, tid; bool update, wake, added; } call[MAX_CPUS];
    struct { unsigned word; int tid; } ack[MAX_CPUS];
    unsigned detail_count, boundary, last_activity;
    char detail[32][136];
};

static bool te_profile(struct te_state *t, int i, const char *line)
{
    unsigned long hit, miss;
    if (t->seen[i] || sscanf(line, "%*s %lu %lu", &hit, &miss) != 2 ||
        miss || hit < t->hits[i])
        return false;
    t->seen[i] = true;
    return true;
}

/* Detail is direct-console only. The compact summary carries the clip flag. */
static void te_note(struct te_state *t, struct record *r, const char *name,
                    unsigned long long a, unsigned long long b)
{
    if (t->detail_count < COUNT(t->detail)) {
        char *s = t->detail[t->detail_count++];
        snprintf(s, sizeof(t->detail[0]), "TE %.6f cpu=%d tid=%d %s %llx %llx",
                 r->time, r->cpu, r->tid, name, a, b);
    } else {
        t->flags |= 128; /* Supplementary console detail clipped. */
    }
}

static void te_pending(struct te_state *t, struct record *r, bool irq)
{
    unsigned word, offset;
    int end = 0;
    const char *p = strstr(r->data, " value=");
    if (!p || sscanf(p, " value=%x bank=%x%n", &word, &offset, &end) != 2 ||
        strcmp(p + end, "\n") || offset != 0x80008) {
        t->invalid = true;
        return;
    }
    if (t->phase > 8) return;
    if (t->ack[r->cpu].word) t->invalid = true;
    t->ack[r->cpu].word = word;
    t->ack[r->cpu].tid = r->tid;
    te_note(t, r, irq ? "irq-Q" : "other-Q", word, offset);
    if (t->phase != 5) return;
    t->last_activity = (unsigned)(r->time * 1000000 + 0.5);
    if (t->last_activity == t->start || t->last_activity == t->last) t->flags |= 8;
    struct te_counts *c = &t->running;
    unsigned bits = (word >> 25) & 3;
    c->reads++;
    if (irq) {
        c->irq_reads++;
        c->irq_bits |= bits;
    } else {
        c->outside++;
        c->outside_bits |= bits;
    }
    if (bits && !c->first)
        c->first = (unsigned)(r->time * 1000000 + 0.5);
}

static void te_ack(struct te_state *t, struct record *r)
{
    if (t->phase > 8) return;
    const char *p = strstr(r->data, " arg=");
    unsigned offset, word;
    if (!p || sscanf(p, " arg=%x val=%x", &offset, &word) != 2 ||
        offset != 0x80008 || !word || t->ack[r->cpu].word != word ||
        t->ack[r->cpu].tid != r->tid)
        t->invalid = true;
    t->ack[r->cpu].word = 0;
}

static bool te_event(struct te_state *t, struct record *r, int i)
{
    if (i == TE_on)
        t->on_seen = true;
    if (i < TE_pm_begin)
        t->output_enable = false;
    unsigned long long v[5] = {0};
    const char *p = strstr(r->data, " a=");
    t->hits[i]++;
    for (int k = 0; k < te_sites[i].fields; k++) {
        char key;
        int n = 0;
        if (!p || sscanf(p, " %c=%llx%n", &key, &v[k], &n) != 2 ||
            key != 'a' + k || (i != TE_base && i != TE_compare && v[k] > UINT32_MAX))
            return false;
        p += n;
    }
    if (p && strcmp(p, "\n"))
        return false;
    unsigned us = (unsigned)(r->time * 1000000 + 0.5);
    if (i >= TE_fs_flags) {
        t->sender_value = i == TE_fs_flags || i == TE_fs_test ? (v[0] >> 6) & 1 : v[0];
        return true;
    }
    if (i >= TE_pm_begin) {
        struct panel_note note = {us, (unsigned)v[0], r->cpu, r->tid, i};
        if (!t->on_seen) {
            t->before[t->pre_count++ % COUNT(t->before)] = note;
        } else {
            if (t->post_count < COUNT(t->after))
                t->after[t->post_count] = note;
            t->post_count++;
        }
        return true;
    }
    unsigned a = v[0], b = v[1];
    if (t->phase == 5 && i >= TE_enable) {
        t->last_activity = us;
        if (us == t->last) t->flags |= 8;
    }
    if (i == TE_panel) {
        if (t->phase || !r->tid)
            return false;
        t->tid = r->tid;
        t->phase = 1;
    }
    if (i <= TE_tail_put || i == TE_enable || i == TE_clear || i == TE_reset ||
        (t->phase && t->phase <= 8 && i != TE_compare))
        te_note(t, r, te_sites[i].name + 4, v[0], v[1]);
    if (i == TE_panel)
        return true;
    if (i >= TE_outer && i <= TE_drop && r->tid != t->tid) {
        /* Unrelated core waits can occur on other tasks. */
        return i >= TE_inner;
    }
    switch (i) {
    case TE_outer:
        if (t->phase != 1) return false;
        t->phase = a ? 11 : 2;
        break;
    case TE_wait:
        if (t->phase != 2) return false;
        t->phase = 3;
        break;
    case TE_inner:
        if (t->phase != 3 || a) return false;
        t->phase = b ? 12 : 4;
        break;
    case TE_base:
    case TE_compare:
        if (i == TE_base) {
            if (t->phase != 4) return false;
            t->phase = 5;
            t->initial = v[0];
            t->start = us;
            t->boundary = t->flags & 7;
        } else {
            if (t->phase != 5 || v[0] != t->initial || t->current != t->initial)
                return false;
            t->queued = true;
        }
        t->current = v[1];
        t->last = us;
        t->comparisons++;
        if (t->last_activity == us) t->flags |= 8;
        t->snapshot = t->running;
        break;
    case TE_finish:
        if (t->phase != 5 || !t->queued || (!!a != (t->initial != t->current)))
            return false;
        t->phase = 6;
        t->result = a ? 2 : 1;
        break;
    case TE_drop:
        if (a) return false;
        if (t->phase == 5 && !t->queued && t->initial != t->current)
            t->result = 3;
        else if (t->phase != 6) return false;
        t->phase = 7;
        break;
    case TE_done:
        if (t->phase == 12) t->result = 5;
        else if (t->phase != 7) return false;
        t->phase = 8;
        break;
    case TE_put:
        if (t->phase != 8) return false;
        t->phase = 9;
        break;
    case TE_put_end:
        if (t->phase != 9) return false;
        t->phase = 10;
        break;
    }
    if (i == TE_enable && !v[3] && !v[4]) {
        if (a != 0x80004 || v[2] > 1 || ((b >> 25) & 3) != 3*v[2])
            return false;
        t->output_enable = v[2] != 0;
        t->flags = (t->flags & ~3u) | (v[2] ? 1 : 2);
    }
    if (i == TE_clear && (a != 0x80008 || b != 0x2000000)) return false;
    if (i == TE_reset) t->flags = (t->flags & ~3u) | 4;
    if (t->phase != 5) return true;
    if (i == TE_reset) t->flags |= 16;
    if (i == TE_check) t->flags |= 32;
    if (i == TE_other) t->flags |= 64;
    struct te_counts *c = &t->running;
    typeof(t->call[0]) *call = &t->call[r->cpu];
    if (i == TE_enable && !v[3] && !v[4]) c->enables++;
    if (i == TE_clear) c->clears++;
    if (i == TE_be || i == TE_dispatch) c->dispatch++;
    if (i == TE_rise && !a && b == 1 && (v[2] & 1)) c->rise++;
    if (i == TE_fall && !a && b == 1 && (v[2] & 1)) c->fall++;
    if (i == TE_call_r || i == TE_call_f || i == TE_call_v) {
        if (call->site || a) return false;
        call->site = i;
        call->tid = r->tid;
        c->calls++;
    } else if (i == TE_ret_r || i == TE_ret_f || i == TE_ret_v) {
        if (i == TE_ret_v && !call->site) return true; /* Shared branch target. */
        if (call->site != i-1 || call->tid != r->tid || a > 1 ||
            call->update != call->wake || call->wake != !!a) return false;
        c->accepted += a;
        memset(call, 0, sizeof(*call));
    } else if (call->site && (i == TE_update || i == TE_add || i == TE_wake)) {
        if (call->tid != r->tid || a) return false;
        if (i == TE_update) {
            if (call->update) return false;
            call->update = true;
        } else if (i == TE_add) {
            if (!call->update || call->wake || call->added || !b) return false;
            call->added = true;
            c->adds++;
        } else {
            if (!call->update || call->wake) return false;
            call->wake = true;
            c->wakes++;
        }
    }
    return true;
}

/* Exactly 30 bytes in unpadded base64url. Never let a diagnostic carry into another field. */
static void te_summary(struct te_state *t, char out[45])
{
    const struct te_counts *c = &t->snapshot;
    for (unsigned cpu = 0; cpu < MAX_CPUS; ++cpu)
        if (t->call[cpu].site || t->ack[cpu].word)
            t->invalid = true;
    unsigned fields[] = {
        t->phase == 11 ? 4 : t->result, t->boundary | (t->flags & ~7u), t->comparisons,
        c->reads, c->irq_reads, c->outside, c->irq_bits, c->outside_bits,
        c->dispatch, c->rise, c->fall, c->calls, c->accepted, c->adds,
        c->wakes, c->clears, c->enables, t->initial & 255
    };
    if (!t->phase) {
        out[0] = 0;
        return;
    }
    if (t->invalid || (t->phase != 10 && t->phase != 11)) {
        strcpy(out, " te=invalid");
        return;
    }
    static const char alphabet[] =
        "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_";
    unsigned times[] = {t->start, t->last, c->first};
    unsigned char data[30];
    _Static_assert(COUNT(times)*4 + COUNT(fields) == sizeof(data), "TE summary size");
    for (size_t i = 0; i < COUNT(times); ++i)
        for (unsigned j = 0; j < 4; ++j)
            data[4*i+j] = times[i] >> (24-8*j);
    for (size_t i = 0; i < COUNT(fields); ++i) {
        if (fields[i] > 255) {
            strcpy(out, " te=limit");
            return;
        }
        data[12+i] = fields[i];
    }
    memcpy(out, " te=", 4);
    for (unsigned i = 0; i < sizeof(data); i += 3) {
        unsigned value = data[i] << 16 | data[i+1] << 8 | data[i+2];
        for (unsigned j = 0; j < 4; ++j)
            out[4 + 4*(i/3) + j] = alphabet[(value >> (18-6*j)) & 63];
    }
    out[44] = 0;
}
