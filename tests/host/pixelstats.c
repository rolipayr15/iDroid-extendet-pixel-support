// SPDX-License-Identifier: GPL-3.0-or-later
#include "../../app/jni/pixel_stats.h"
#include <assert.h>

int main(void) {
  struct PixelStats s = {0};
  assert(pixel_percentile(&s, 95) == -1);
  for (int i = 1; i <= 61; ++i)
    pixel_present(&s, i * 16666667LL, i * 16666667LL - 1000000);
  assert(s.shown == 61 && s.intervals == 60 && s.ready_ns == 61000000);
  assert(pixel_percentile(&s, 95) == 17 && !s.over25);
  pixel_present(&s, s.last_ns, 0);
  pixel_present(&s, 0, 0);
  assert(s.stale == 1 && s.missing == 1 && s.shown == 61);
  pixel_present(&s, s.last_ns + 300000000LL, 0);
  assert(s.over25 == 1 && s.over50 == 1 && s.worst_ns == 300000000);
  assert(pixel_percentile(&s, 99) == 250);
}
