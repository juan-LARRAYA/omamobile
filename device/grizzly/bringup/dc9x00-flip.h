/* SPDX-License-Identifier: GPL-2.0-only */
#ifndef GRIZZLY_DC9X00_FLIP_H
#define GRIZZLY_DC9X00_FLIP_H

/* Offline output 0. No hardware provider is installed. */
#define DC9_FRAME_START 1U

struct drm_pending_vblank_event;

enum dc9_phase {
	DC9_IDLE,
	DC9_PENDING,
	DC9_DRAINING,
};

/* Internal action, never return this directly as irqreturn_t. */
enum dc9_action {
	DC9_IGNORE,
	DC9_ACKED,
	DC9_MASK_AND_DRAIN,
};

enum dc9_result {
	DC9_PRESENTED,
	DC9_TIMED_OUT,
	DC9_DISABLED,
	DC9_ACK_FAILED,
	DC9_TRIGGER_FAILED,
};

/*
 * Serialize all transitions and callbacks under the DRM event lock.
 * trigger and ack return zero on success. Callbacks cannot sleep or
 * re-enter. send consumes the whole event,
 * setting a negative fence error before delivery on failure. It also
 * completes flip_done when there is no userspace out-fence.
 */
struct dc9_ops {
	int (*trigger)(void *data, unsigned long long id);
	int (*ack)(void *data, unsigned int w1c);
	void (*send)(void *data, struct drm_pending_vblank_event *event,
		     enum dc9_result result);
};

struct dc9_flip {
	const struct dc9_ops *ops;
	void *data;
	struct drm_pending_vblank_event *event;
	unsigned long long id;
	enum dc9_phase phase;
	enum dc9_result error;
};

/* Fresh proof required for each arm, including after a successful flip. */
struct dc9_quiet {
	int masked;
	int irq_drained;
	int source_off;
	int pending_clear;
	int overflow_clear;
};

static inline int dc9_quiescent(const struct dc9_quiet *q)
{
	return q->masked == 1 && q->irq_drained == 1 && q->source_off == 1 &&
	       q->pending_clear == 1 && q->overflow_clear == 1;
}

/* Return true only to the caller responsible for scheduling recovery. */
static inline int dc9_abort(struct dc9_flip *f, unsigned long long id,
			    enum dc9_result error)
{
	if (f->phase != DC9_PENDING || f->id != id || error == DC9_PRESENTED)
		return 0;
	f->phase = DC9_DRAINING;
	f->error = error;
	return 1;
}

/*
 * Zero rejects without taking ownership. A nonzero return is the cookie
 * for the timeout worker, even if trigger failed and needs recovery.
 * The caller serializes setup against teardown and provides the quiet
 * checks immediately before arming. Never recycle a cookie on wrap.
 */
static inline unsigned long long
dc9_submit(struct dc9_flip *f, struct drm_pending_vblank_event **event,
	   const struct dc9_quiet *q)
{
	if (f->phase != DC9_IDLE || !*event || !dc9_quiescent(q) ||
	    f->id == ~0ULL)
		return 0;
	f->id++;
	f->event = *event;
	*event = 0;
	f->phase = DC9_PENDING;
	if (f->ops->trigger(f->data, f->id))
		dc9_abort(f, f->id, DC9_TRIGGER_FAILED);
	return f->id;
}

static inline void dc9_finish(struct dc9_flip *f, enum dc9_result result)
{
	struct drm_pending_vblank_event *event = f->event;

	f->event = 0;
	f->phase = DC9_IDLE;
	f->ops->send(f->data, event, result);
}

/*
 * latched_id must come from evidence tied to this interrupt snapshot,
 * never from reading f->id at IRQ time. Zero means unknown. No D1
 * hardware tag is assumed. The overflow latch is a separate register.
 */
static inline enum dc9_action
dc9_irq(struct dc9_flip *f, unsigned int pending, unsigned long long latched_id)
{
	if (!(pending & DC9_FRAME_START))
		return DC9_IGNORE;
	if (f->ops->ack(f->data, DC9_FRAME_START)) {
		dc9_abort(f, f->id, DC9_ACK_FAILED);
		return DC9_MASK_AND_DRAIN;
	}
	if (f->phase == DC9_PENDING && f->id == latched_id)
		dc9_finish(f, DC9_PRESENTED);
	return DC9_ACKED;
}

/*
 * Mask, synchronize_irq, stop fetch and clear owned status outside the
 * event lock. Recheck the cookie under lock before releasing the event.
 */
static inline int dc9_recover(struct dc9_flip *f, unsigned long long id,
			      const struct dc9_quiet *q, int fetch_stopped)
{
	if (f->phase != DC9_DRAINING || f->id != id ||
	    fetch_stopped != 1 || !dc9_quiescent(q))
		return 0;
	dc9_finish(f, f->error);
	return 1;
}

#endif
