/* SPDX-License-Identifier: MIT
 * Shared bits of the native Omamobile helpers (call-watch, cell-watch,
 * doubletap): a growing string, JSON strings written the way Python's
 * json.dumps writes them (ensure_ascii: non-ASCII as \uXXXX), and running a
 * command with a timeout, as subprocess.run does. Header-only: each helper
 * is a single translation unit. */
#pragma once
#ifndef _GNU_SOURCE
#define _GNU_SOURCE
#endif
#include <errno.h>
#include <fcntl.h>
#include <poll.h>
#include <signal.h>
#include <stdarg.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/epoll.h>
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>

typedef struct { char *s; size_t n, cap; } buf_t;

static __attribute__((unused)) void buf_add(buf_t *b, const char *p, size_t n) {
	if (b->n + n + 1 > b->cap) {
		size_t cap = b->cap ? b->cap : 256;
		while (cap < b->n + n + 1) cap *= 2;
		char *s = realloc(b->s, cap);
		if (!s) abort();
		b->s = s, b->cap = cap;
	}
	memcpy(b->s + b->n, p, n);
	b->n += n;
	b->s[b->n] = 0;
}
static __attribute__((unused)) void buf_str(buf_t *b, const char *p) { buf_add(b, p, strlen(p)); }
static __attribute__((unused)) void buf_printf(buf_t *b, const char *fmt, ...) {
	char tmp[128];
	va_list ap;
	va_start(ap, fmt);
	int n = vsnprintf(tmp, sizeof tmp, fmt, ap);
	va_end(ap);
	if (n > 0) buf_add(b, tmp, (size_t)n < sizeof tmp ? (size_t)n : sizeof tmp - 1);
}
static __attribute__((unused)) void buf_reset(buf_t *b) { b->n = 0; if (b->s) b->s[0] = 0; }

/* One UTF-8 code point from *p (advances it); invalid bytes read as U+FFFD,
 * as Python decodes D-Bus strings (they are valid UTF-8 by the spec). */
static __attribute__((unused)) uint32_t utf8_next(const unsigned char **p) {
	const unsigned char *s = *p;
	uint32_t c = s[0];
	int len = c < 0x80 ? 1 : (c >> 5) == 6 ? 2 : (c >> 4) == 14 ? 3 : (c >> 3) == 30 ? 4 : 0;
	if (!len) { *p = s + 1; return 0xFFFD; }
	if (len == 1) { *p = s + 1; return c; }
	c &= 0x3F >> (len - 1);
	for (int i = 1; i < len; i++) {
		if ((s[i] & 0xC0) != 0x80) { *p = s + i; return 0xFFFD; }
		c = c << 6 | (s[i] & 0x3F);
	}
	*p = s + len;
	return c;
}

/* A JSON string literal, byte for byte as json.dumps (ensure_ascii=True). */
static __attribute__((unused)) void buf_json_str(buf_t *b, const char *str) {
	const unsigned char *p = (const unsigned char *)(str ? str : "");
	buf_add(b, "\"", 1);
	while (*p) {
		uint32_t c = utf8_next(&p);
		switch (c) {
		case '"': buf_add(b, "\\\"", 2); continue;
		case '\\': buf_add(b, "\\\\", 2); continue;
		case '\n': buf_add(b, "\\n", 2); continue;
		case '\r': buf_add(b, "\\r", 2); continue;
		case '\t': buf_add(b, "\\t", 2); continue;
		case '\b': buf_add(b, "\\b", 2); continue;
		case '\f': buf_add(b, "\\f", 2); continue;
		}
		if (c >= 0x20 && c < 0x80) { char ch = (char)c; buf_add(b, &ch, 1); }
		else if (c < 0x10000) buf_printf(b, "\\u%04x", c);
		else { c -= 0x10000; buf_printf(b, "\\u%04x\\u%04x", 0xD800 + (c >> 10), 0xDC00 + (c & 0x3FF)); }
	}
	buf_add(b, "\"", 1);
}

static __attribute__((unused)) double mono_now(void) {
	struct timespec ts;
	clock_gettime(CLOCK_MONOTONIC, &ts);
	return ts.tv_sec + ts.tv_nsec / 1e9;
}

/* Run argv (PATH lookup) with stdin from /dev/null and stderr discarded,
 * waiting at most timeout_s; it is killed past that. With out, its stdout
 * (up to outsz-1 bytes) is captured there, else discarded. Returns the exit
 * status, or -1 (not started, killed, timed out). */
static __attribute__((unused)) int run_cmd(char *const argv[], double timeout_s, char *out, size_t outsz) {
	int pfd[2] = {-1, -1};
	if (out && pipe2(pfd, O_CLOEXEC) < 0) return -1;
	pid_t pid = fork();
	if (pid < 0) {
		if (out) close(pfd[0]), close(pfd[1]);
		return -1;
	}
	if (pid == 0) {
		int null = open("/dev/null", O_RDWR);
		dup2(null, 0);
		dup2(out ? pfd[1] : null, 1);
		dup2(null, 2);
		sigset_t none;
		sigemptyset(&none);
		sigprocmask(SIG_SETMASK, &none, NULL);
		signal(SIGPIPE, SIG_DFL);
		execvp(argv[0], argv);
		_exit(127);
	}
	size_t got = 0;
	double end = mono_now() + timeout_s;
	if (out) {
		close(pfd[1]);
		for (;;) {
			int left = (int)((end - mono_now()) * 1000);
			if (left <= 0) break;
			struct pollfd p = {pfd[0], POLLIN, 0};
			if (poll(&p, 1, left) <= 0) { if (errno == EINTR) continue; break; }
			ssize_t r = read(pfd[0], out + got, outsz - 1 - got);
			if (r <= 0) break;
			got += (size_t)r;
			if (got >= outsz - 1) break;
		}
		out[got] = 0;
		close(pfd[0]);
	}
	int status;
	for (;;) {
		pid_t w = waitpid(pid, &status, WNOHANG);
		if (w == pid) break;
		if (w < 0 && errno != EINTR) return -1;
		if (mono_now() >= end) {
			kill(pid, SIGKILL);
			waitpid(pid, &status, 0);
			return -1;
		}
		struct timespec ts = {0, 5 * 1000 * 1000};
		nanosleep(&ts, NULL);
	}
	return WIFEXITED(status) ? WEXITSTATUS(status) : -1;
}

/* Write a whole line to stdout; false when stdout is gone. */
static __attribute__((unused)) int put_line(const char *s, size_t n) {
	while (n) {
		ssize_t w = write(1, s, n);
		if (w < 0) { if (errno == EINTR) continue; return 0; }
		s += w, n -= (size_t)w;
	}
	return 1;
}

#ifdef SD_EVENT_DEFAULT
static __attribute__((unused)) int on_quit_signal(sd_event_source *s, const struct signalfd_siginfo *si, void *u) {
	(void)si, (void)u;
	sd_event_exit(sd_event_source_get_event(s), 0);
	return 0;
}
/* SIGTERM, SIGINT and SIGHUP end the loop (the shell stopping its Process). */
static __attribute__((unused)) void quit_on_signals(sd_event *e) {
	sigset_t set;
	sigemptyset(&set);
	sigaddset(&set, SIGTERM), sigaddset(&set, SIGINT), sigaddset(&set, SIGHUP);
	sigprocmask(SIG_BLOCK, &set, NULL);
	sd_event_add_signal(e, NULL, SIGTERM, on_quit_signal, NULL);
	sd_event_add_signal(e, NULL, SIGINT, on_quit_signal, NULL);
	sd_event_add_signal(e, NULL, SIGHUP, on_quit_signal, NULL);
}

static __attribute__((unused)) int on_stdout_gone(sd_event_source *s, int fd, uint32_t revents, void *u) {
	(void)fd, (void)u;
	if (revents & (EPOLLHUP | EPOLLERR)) sd_event_exit(sd_event_source_get_event(s), 0);
	return 0;
}
/* End the loop as soon as the reader of stdout goes away (the shell
 * restarting), not only at the next write: a quiet watcher would otherwise
 * outlive it, and call-watch would keep its bus name and sleep hold.
 * A stdout epoll can't watch (a regular file) is left alone. */
static __attribute__((unused)) void quit_on_stdout_close(sd_event *e) {
	sd_event_add_io(e, NULL, 1, 0, on_stdout_gone, NULL);
}
#endif

/* Run argv (PATH lookup) with this process's stdout/stderr, and wait for it,
 * as subprocess.run(argv) without capture. Returns the exit status or -1. */
static __attribute__((unused)) int run_wait(char *const argv[]) {
	pid_t pid = fork();
	if (pid < 0) return -1;
	if (pid == 0) {
		sigset_t none;
		sigemptyset(&none);
		sigprocmask(SIG_SETMASK, &none, NULL);
		signal(SIGPIPE, SIG_DFL);
		execvp(argv[0], argv);
		_exit(127);
	}
	int status;
	while (waitpid(pid, &status, 0) < 0)
		if (errno != EINTR) return -1;
	return WIFEXITED(status) ? WEXITSTATUS(status) : -1;
}
