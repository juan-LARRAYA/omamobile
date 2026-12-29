// SPDX-License-Identifier: MIT
/* Host-only TE codec harness. The production header is included unchanged;
 * encode-from-fields fills a decodable state and calls te_summary(). */
#include <ctype.h>
#include <stdbool.h>
#include <stddef.h>
#include <stdio.h>
#include <string.h>
#include "stock-composer-record.h"

#define COUNT(a) (sizeof(a) / sizeof((a)[0]))
#include "stock-composer-te.h"

/* Decoder field order: baseline, last, first, then 18 scalar fields. */
#define INPUTS 21

static void layout(void)
{
    printf("size=%zu\n", sizeof(struct te_state));
    printf("baseline_us=%zu\n", offsetof(struct te_state, start));
    printf("last_compare_us=%zu\n", offsetof(struct te_state, last));
    printf("first_te_read_us=%zu\n", offsetof(struct te_state, snapshot.first));
    printf("result=%zu\n", offsetof(struct te_state, result));
    printf("flags=%zu\n", offsetof(struct te_state, flags));
    printf("comparisons=%zu\n", offsetof(struct te_state, comparisons));
    printf("reads=%zu\n", offsetof(struct te_state, snapshot.reads));
    printf("irq_reads=%zu\n", offsetof(struct te_state, snapshot.irq_reads));
    printf("outside_reads=%zu\n", offsetof(struct te_state, snapshot.outside));
    printf("irq_te_mask=%zu\n", offsetof(struct te_state, snapshot.irq_bits));
    printf("outside_te_mask=%zu\n", offsetof(struct te_state, snapshot.outside_bits));
    printf("dispatches=%zu\n", offsetof(struct te_state, snapshot.dispatch));
    printf("rising=%zu\n", offsetof(struct te_state, snapshot.rise));
    printf("falling=%zu\n", offsetof(struct te_state, snapshot.fall));
    printf("calls=%zu\n", offsetof(struct te_state, snapshot.calls));
    printf("accepted=%zu\n", offsetof(struct te_state, snapshot.accepted));
    printf("count_adds=%zu\n", offsetof(struct te_state, snapshot.adds));
    printf("wakes=%zu\n", offsetof(struct te_state, snapshot.wakes));
    printf("clears=%zu\n", offsetof(struct te_state, snapshot.clears));
    printf("enables=%zu\n", offsetof(struct te_state, snapshot.enables));
    printf("initial_count_low_byte=%zu\n", offsetof(struct te_state, initial));
}

static int encode(const unsigned long v[INPUTS])
{
    struct te_state t;
    char out[45];

    memset(&t, 0, sizeof(t));
    /* Input order is the decoder's FIELDS order. */
    t.start = v[0];
    t.last = v[1];
    t.snapshot.first = v[2];
    /* result 4 is recorded by phase 11; every other row uses phase 10. */
    t.phase = v[3] == 4 ? 11 : 10;
    t.result = v[3];
    t.flags = v[4];
    t.boundary = v[4] & 7;
    t.comparisons = v[5];
    t.snapshot.reads = v[6];
    t.snapshot.irq_reads = v[7];
    t.snapshot.outside = v[8];
    t.snapshot.irq_bits = v[9];
    t.snapshot.outside_bits = v[10];
    t.snapshot.dispatch = v[11];
    t.snapshot.rise = v[12];
    t.snapshot.fall = v[13];
    t.snapshot.calls = v[14];
    t.snapshot.accepted = v[15];
    t.snapshot.adds = v[16];
    t.snapshot.wakes = v[17];
    t.snapshot.clears = v[18];
    t.snapshot.enables = v[19];
    t.initial = v[20];

    te_summary(&t, out);
    if (strncmp(out, " te=", 4))
        return -1;
    if (strlen(out + 4) != 40) {
        printf("bad:%s\n", out + 1);
        return 0;
    }
    printf("ok:%s\n", out + 4);
    return 0;
}

static int empty(void)
{
    struct te_state t;
    char out[45] = "sentinel";

    memset(&t, 0, sizeof(t));
    te_summary(&t, out);
    if (out[0]) {
        printf("bad:%s\n", out);
        return 0;
    }
    printf("empty\n");
    return 0;
}

static int encode_line(const char *line)
{
    unsigned long v[INPUTS];
    int used = 0;
    int n = sscanf(line,
                   "%lu %lu %lu %lu %lu %lu %lu %lu %lu %lu %lu "
                   "%lu %lu %lu %lu %lu %lu %lu %lu %lu %lu %n",
                   &v[0], &v[1], &v[2], &v[3], &v[4], &v[5], &v[6], &v[7],
                   &v[8], &v[9], &v[10], &v[11], &v[12], &v[13], &v[14],
                   &v[15], &v[16], &v[17], &v[18], &v[19], &v[20], &used);

    if (n != INPUTS)
        return -1;
    while (line[used] && isspace((unsigned char)line[used]))
        used++;
    if (line[used])
        return -1;
    if (encode(v))
        return -1;
    return 0;
}

int main(void)
{
    char line[1024];

    if (!fgets(line, sizeof(line), stdin))
        return 0;
    if (!strcmp(line, "layout\n")) {
        layout();
        return 0;
    }
    if (!strcmp(line, "empty\n"))
        return empty();
    do {
        if (encode_line(line))
            return 2;
    } while (fgets(line, sizeof(line), stdin));
    return 0;
}
