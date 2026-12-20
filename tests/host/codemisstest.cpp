// SPDX-License-Identifier: GPL-3.0-or-later
#include "../../kernel/code_misses.h"
#include <cassert>
#include <cstdio>
int main() {
  idroid::CodeMissCache cache;
  constexpr uint64_t pc = 0x180123400ull;
  assert(!cache.missed(0) && !cache.missed(pc));
  cache.remember_locked(pc);
  assert(cache.missed(pc) && !cache.missed(pc + 4));
  assert(!cache.missed(pc + (1ull << 32)));
  cache.remember_locked(pc + (1ull << 32));
  assert(!cache.missed(pc) && cache.missed(pc + (1ull << 32)));
  cache.clear_locked();
  assert(!cache.missed(pc + (1ull << 32)));
  for (int i = 0; i < 8192; ++i) {
    const auto at = pc + i * 4;
    assert(!cache.missed(at));
    cache.remember_locked(at);
    assert(cache.missed(at));
    if (i % 127 == 0) { cache.clear_locked(); assert(!cache.missed(at)); }
  }
  puts("Code lookup miss cache: exact keys, collisions, invalidation passed");
}
