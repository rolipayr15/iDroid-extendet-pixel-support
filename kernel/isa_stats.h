// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once

#include <atomic>
#include <cstdint>
#include "log.h"

namespace idroid::isa_compat {

// Allocated before fork. Signal handlers only increment lock-free counters.
// The panel thread takes approximate cumulative snapshots outside the handler.
static_assert(std::atomic<uint64_t>::is_always_lock_free);
struct Stats {
  std::atomic<uint64_t> patched{}, words{}, saved{}, rewrite_ns{};
  std::atomic<uint64_t> pac{}, pacga{}, jscvt{}, sha3{}, ldapr{};

  std::atomic<uint64_t> range_miss{}, cache_hit{};

  void report() const {
    auto read = [](const auto& n) { return static_cast<unsigned long long>(n.load(std::memory_order_relaxed)); };
    logf("ikernel: ISA cumulative: page traps %llu, words %llu, bytes skipped %llu, rewrite us %llu, "
         "emulated PAC %llu PACGA %llu JSCVT %llu SHA3 %llu LDAPR %llu, range misses %llu cached %llu",
         read(patched), read(words), read(saved), read(rewrite_ns) / 1000,
         read(pac), read(pacga), read(jscvt), read(sha3), read(ldapr), read(range_miss), read(cache_hit));
  }
};
inline Stats* stats = nullptr;

}  // namespace idroid::isa_compat
