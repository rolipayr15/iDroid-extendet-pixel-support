// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once
#include <stdint.h>

// No allocation, I/O or sorting in the display callbacks. One bin per ms.
// Keep the full maximum even for long stalls or a static screen.
struct PixelStats {
  int64_t last_ns, worst_ns, ready_ns;
  unsigned bins[251], shown, missing, stale, intervals, over25, over50, ready_samples;
};

static inline void pixel_present(struct PixelStats* s, int64_t glass, int64_t ready) {
  if (glass <= 0) { ++s->missing; return; }
  if (glass <= s->last_ns) { ++s->stale; return; }
  if (s->last_ns) {
    const int64_t gap = glass - s->last_ns;
    const int64_t ms = (gap + 500000) / 1000000;
    ++s->bins[ms < 250 ? ms : 250];
    ++s->intervals;
    s->over25 += gap > 25000000;
    s->over50 += gap > 50000000;
    if (gap > s->worst_ns) s->worst_ns = gap;
  }
  if (ready > 0 && ready < glass) {
    s->ready_ns += glass - ready;
    ++s->ready_samples;
  }
  s->last_ns = glass;
  ++s->shown;
}

static inline int pixel_percentile(const struct PixelStats* s, unsigned percent) {
  if (!s->intervals) return -1;
  unsigned n = 0;
  for (int i = 0; i <= 250; ++i) {
    n += s->bins[i];
    if (n * 100 >= percent * s->intervals) return i;
  }
  return -1;
}
