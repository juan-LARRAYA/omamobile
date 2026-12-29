// SPDX-License-Identifier: GPL-2.0-only
/* Simulated callbacks only. No kernel module or device access. */
#include "dc9x00-flip.h"

#define CHECK(x) do { if (!(x)) __builtin_trap(); } while (0)
#define MIXED 0x06000001U

struct drm_pending_vblank_event {
	int flip_done;
	int has_fence;
	int signals;
	enum dc9_result result;
};

struct test {
	struct dc9_flip flip;
	int triggers;
	int acks;
	int deliveries;
	int fail_ack;
	int fail_trigger;
};

static const struct dc9_quiet quiet = { 1, 1, 1, 1, 1 };

static int trigger(void *data, unsigned long long id)
{
	struct test *t = data;

	CHECK(t->flip.phase == DC9_PENDING && t->flip.id == id);
	CHECK(t->flip.event && !t->flip.event->flip_done);
	t->triggers++;
	return -t->fail_trigger;
}

static int ack(void *data, unsigned int w1c)
{
	struct test *t = data;

	CHECK(w1c == 1 && (!t->flip.event || !t->flip.event->flip_done));
	t->acks++;
	return -t->fail_ack;
}

static void send(void *data, struct drm_pending_vblank_event *e,
		 enum dc9_result result)
{
	struct test *t = data;

	CHECK(!t->flip.event && t->flip.phase == DC9_IDLE && !e->flip_done);
	if (result == DC9_PRESENTED)
		CHECK(t->acks && !t->fail_ack);
	e->result = result;
	if (e->has_fence)
		e->signals++;
	e->flip_done++;
	t->deliveries++;
}

static const struct dc9_ops ops = { trigger, ack, send };

static void lifecycle(void)
{
	struct test t = { .flip = { .ops = &ops, .data = &t } };
	struct dc9_flip *f = &t.flip;
	struct drm_pending_vblank_event a = { .has_fence = 1 }, b = { 0 };
	struct drm_pending_vblank_event *event = &a;
	struct dc9_quiet dirty = quiet;

	dirty.pending_clear = 0;
	CHECK(!dc9_submit(f, &event, &dirty));
	CHECK(event == &a && !t.triggers);
	CHECK(dc9_irq(f, MIXED, 1) == DC9_ACKED && !t.deliveries);
	CHECK(dc9_submit(f, &event, &quiet) == 1 && !event);
	event = &b;
	CHECK(!dc9_submit(f, &event, &quiet) && event == &b);
	CHECK(dc9_irq(f, MIXED, 0) == DC9_ACKED && !t.deliveries);
	CHECK(dc9_irq(f, MIXED, 1) == DC9_ACKED);
	CHECK(a.flip_done == 1 && a.signals == 1 && a.result == DC9_PRESENTED);
	CHECK(dc9_irq(f, 1, 1) == DC9_ACKED && t.deliveries == 1);
	CHECK(dc9_submit(f, &event, &quiet) == 2 && !event);
	CHECK(dc9_irq(f, 1, 1) == DC9_ACKED && !b.flip_done);
	CHECK(!dc9_abort(f, 1, DC9_TIMED_OUT));
	CHECK(dc9_irq(f, 1, 2) == DC9_ACKED);
	CHECK(b.flip_done == 1 && !b.signals && t.deliveries == 2);
	f->id = ~0ULL;
	event = &a;
	CHECK(!dc9_submit(f, &event, &quiet) && event == &a);
}

static void recovery(enum dc9_result reason)
{
	struct test t = { .flip = { .ops = &ops, .data = &t } };
	struct dc9_flip *f = &t.flip;
	struct drm_pending_vblank_event a = { .has_fence = 1 };
	struct drm_pending_vblank_event b = { .has_fence = 1 };
	struct drm_pending_vblank_event *event = &a;
	struct dc9_quiet dirty = quiet;
	int *checks[] = { &dirty.masked, &dirty.irq_drained, &dirty.source_off,
			  &dirty.pending_clear, &dirty.overflow_clear };

	t.fail_trigger = reason == DC9_TRIGGER_FAILED;
	CHECK(dc9_submit(f, &event, &quiet) == 1 && !event);
	if (reason == DC9_ACK_FAILED) {
		t.fail_ack = 1;
		CHECK(dc9_irq(f, MIXED, 1) == DC9_MASK_AND_DRAIN);
		t.fail_ack = 0;
	} else if (!t.fail_trigger) {
		CHECK(dc9_abort(f, 1, reason));
	}
	CHECK(!dc9_abort(f, 1, DC9_DISABLED));
	CHECK(f->phase == DC9_DRAINING && f->error == reason);
	CHECK(dc9_irq(f, MIXED, 1) == DC9_ACKED);
	event = &b;
	CHECK(!dc9_submit(f, &event, &quiet) && event == &b);
	CHECK(!dc9_recover(f, 1, &quiet, 0));
	CHECK(!dc9_recover(f, 1, &quiet, -1));
	CHECK(!dc9_recover(f, 2, &quiet, 1));
	for (unsigned int i = 0; i < sizeof(checks) / sizeof(*checks); i++) {
		*checks[i] = 0;
		CHECK(!dc9_recover(f, 1, &dirty, 1));
		*checks[i] = -1;
		CHECK(!dc9_recover(f, 1, &dirty, 1));
		*checks[i] = 1;
	}
	CHECK(!a.flip_done && !a.signals && !t.deliveries);
	CHECK(dc9_recover(f, 1, &quiet, 1));
	CHECK(a.result == reason && a.signals == 1 && a.flip_done == 1);
	CHECK(!dc9_recover(f, 1, &quiet, 1));
	t.fail_trigger = 0;
	CHECK(dc9_submit(f, &event, &quiet) == 2);
	CHECK(!dc9_recover(f, 1, &quiet, 1));
	CHECK(dc9_irq(f, MIXED, 1) == DC9_ACKED && !b.flip_done);
	CHECK(dc9_irq(f, MIXED, 2) == DC9_ACKED);
	CHECK(b.result == DC9_PRESENTED && b.signals == 1 && t.deliveries == 2);
}

/* Enumerate five serialized callbacks. The first terminal action wins. */
static void race(unsigned int order)
{
	struct test t = { .flip = { .ops = &ops, .data = &t } };
	struct dc9_flip *f = &t.flip;
	struct drm_pending_vblank_event a = { .has_fence = 1 };
	struct drm_pending_vblank_event *event = &a;
	enum dc9_result winner = DC9_PRESENTED;
	int decided = 0;

	CHECK(dc9_submit(f, &event, &quiet) == 1);
	for (int i = 0; i < 5; i++, order /= 8) {
		unsigned int op = order % 8;
		int before = t.acks;

		if (!decided && op < 3) {
			winner = op == 0 ? DC9_PRESENTED :
				 op == 1 ? DC9_TIMED_OUT : DC9_DISABLED;
			decided = 1;
		}
		switch (op) {
		case 0:
			CHECK(dc9_irq(f, MIXED, 1) == DC9_ACKED);
			break;
		case 1:
			dc9_abort(f, 1, DC9_TIMED_OUT);
			break;
		case 2:
			dc9_abort(f, 1, DC9_DISABLED);
			break;
		case 3:
			dc9_recover(f, 1, &quiet, 1);
			break;
		case 4:
			CHECK(dc9_irq(f, 1, 0) == DC9_ACKED);
			break;
		default:
			/* TE, TE plus done, or no primary bit (e.g. overflow). */
			CHECK(dc9_irq(f, op == 5 ? MIXED - 1 :
				      op == 6 ? MIXED + 1 : 0, 1) == DC9_IGNORE);
			break;
		}
		CHECK(t.acks == before + (op == 0 || op == 4));
		CHECK(a.signals == a.flip_done && a.signals <= 1);
		if (a.signals)
			CHECK(decided && a.result == winner);
	}
	if (!decided)
		CHECK(dc9_irq(f, 1, 1) == DC9_ACKED);
	dc9_recover(f, 1, &quiet, 1);
	CHECK(a.result == winner && a.signals == 1 && t.deliveries == 1);
}

int main(void)
{
	lifecycle();
	recovery(DC9_TIMED_OUT);
	recovery(DC9_DISABLED);
	recovery(DC9_ACK_FAILED);
	recovery(DC9_TRIGGER_FAILED);
	for (unsigned int i = 0; i < 32768; i++)
		race(i);
	return 0;
}
