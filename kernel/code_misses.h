// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once
#include <atomic>
#include <cstdint>

namespace idroid {
// Direct-mapped hints for repeated negative code-section lookups. A hit can
// only send an instruction through the ordinary software handler. Never
// cache code, successful lookups, write failures, or instruction results.
// Writers serialize via the code ranges lock. Invalidate before publishing
// additions; removals alone cannot invalidate a negative result.
class CodeMissCache {
  static_assert(std::atomic<uint64_t>::is_always_lock_free);
  static constexpr unsigned kSlots = 1024;
  std::atomic<uint64_t> slots_[kSlots]{};
  bool used_ = false;
  static unsigned index(uint64_t pc) {
    return ((pc >> 2) ^ (pc >> 12) ^ (pc >> 22)) & (kSlots - 1);
  }
 public:
  bool missed(uint64_t pc) const {
    return pc && slots_[index(pc)].load(std::memory_order_acquire) == pc;
  }
  void remember_locked(uint64_t pc) {
    used_ = true;
    slots_[index(pc)].store(pc, std::memory_order_release);
  }
  void clear_locked() {
    if (!used_) return;
    for (auto& slot : slots_) slot.store(0, std::memory_order_release);
    used_ = false;
  }
};
}  // namespace idroid
