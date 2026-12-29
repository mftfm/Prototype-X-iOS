#pragma once
#include <algorithm>
#include <cstdint>
#include <cstring>

namespace px_frame {
// Cooling must persist before returning to a faster cadence.
struct ThermalPacing {
  unsigned level = 0, cool_frames = 0;
  unsigned update(unsigned requested, unsigned thermal, unsigned hz) {
    if (thermal >= level) {
      level = thermal;
      cool_frames = 0;
    } else if (++cool_frames >= 180) {
      level = thermal;
      cool_frames = 0;
    }
    const unsigned cap = level >= 3 ? 20 : level == 2 ? 30 : 0;
    return cap ? std::max(requested, (hz + cap - 1) / cap) : requested;
  }
};

inline bool split(unsigned draws, unsigned configured, bool tiles, bool open,
                  bool busy, bool same_targets) {
  if (draws < configured) return false;
  // Never exceed the original hard watchdog bound. Submit at an attachment
  // transition in lighter frames. Keep busy passes batched to the hard cap.
  return draws >= 256 || !tiles || !open || (!busy && !same_targets);
}

// Only read handles whose dirty bits are set. Dynamic offsets belong to
// the constants set (1), even when shared memory is the first set.
template<class Draw, class Bind>
inline void bind_sets(unsigned mask, const Draw& d, Bind bind) {
  if (!mask) return;
  if (mask == 2) {
    bind(1u, 1u, &d.set_constants, true);
    return;
  }
  using Set = decltype(d.set_shared);
  Set handles[4];
  if (mask & 1) handles[0] = d.set_shared;
  if (mask & 2) handles[1] = d.set_constants;
  if (mask & 4) handles[2] = d.texture_sets[0];
  if (mask & 8) handles[3] = d.texture_sets[1];
  for (unsigned i = 0; i < 4;) {
    if (!(mask & (1u << i))) { ++i; continue; }
    const unsigned start = i++;
    while (i < 4 && (mask & (1u << i))) ++i;
    bind(start, i - start, handles + start, start <= 1 && i > 1);
  }
}

struct DepthRepeat {
  unsigned count = 0;
  bool indexed = false;
  bool discard(bool eligible, bool changed, unsigned elements, bool uses_indices) {
    const bool repeated = eligible && !changed && count && count == elements &&
                          indexed == uses_indices;
    count = eligible ? elements : 0;
    indexed = uses_indices;
    return repeated;
  }
};

inline bool identity_copy(bool single, unsigned sx, unsigned sy, float scale,
                          unsigned clamp, bool same_unorm, bool distinct) {
  return single && sx == 1 && sy == 1 && scale == 1.0f && clamp <= 1 &&
         same_unorm && distinct;
}

// VkPipelineCacheHeaderVersionOne is encoded little-endian on Apple targets.
inline bool compatible(const uint8_t* data, size_t size, uint32_t vendor,
                       uint32_t device, const uint8_t* uuid) {
  if (!data || size < 32 || size > (128u << 20)) return false;
  uint32_t words[4];
  std::memcpy(words, data, sizeof(words));
  return words[0] == 32 && words[1] == 1 && words[2] == vendor &&
         words[3] == device && !std::memcmp(data + 16, uuid, 16);
}
}  // namespace px_frame
