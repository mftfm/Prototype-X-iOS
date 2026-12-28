#pragma once
#include <cstddef>
#include <cstdint>
#include <cstring>

// Input is one endian-correct guest block. The renderer allocates whole
// 4x4 blocks even for tail mips, then copies only the logical image extent.
namespace prototype_bc {
enum class Format { BC1, BC1Packed, BC2, BC3, BC4, BC4S, BC5, BC5S, DXT3A };

// Each guest swap permutes bytes within aligned words. A packed pixel can
// occupy just half of such a word. Account for the pixel's own address and
// write precisely the requested number of bytes, including for tail mips.
inline void copy_guest(void* destination, const uint8_t* src, size_t bytes, unsigned mask) {
  auto* dst = static_cast<uint8_t*>(destination);
  if (!mask) {
    std::memcpy(dst, src, bytes);
    return;
  }
  if (bytes < 4 || (reinterpret_cast<uintptr_t>(src) & 3) || (bytes & 3)) {
    for (size_t i = 0; i != bytes; ++i)
      dst[i] = *reinterpret_cast<const uint8_t*>((reinterpret_cast<uintptr_t>(src) + i) ^ mask);
    return;
  }
  for (size_t i = 0; i < bytes; i += 4) {
    dst[i] = src[i + mask];
    dst[i+1] = src[i + (1 ^ mask)];
    dst[i+2] = src[i + (2 ^ mask)];
    dst[i+3] = src[i + (3 ^ mask)];
  }
}

enum class Packed { RGB565, ARGB1555, RGBA4444 };
inline void white_mask(const uint8_t* src, unsigned mask, uint8_t* dst) {
  dst[0] = dst[1] = dst[2] = 255;
  copy_guest(dst + 3, src, 1, mask);
}

inline void packed_rgba(Packed format, uint16_t pixel, uint8_t* dst) {
  if (format == Packed::RGBA4444) {
    for (unsigned c = 0; c < 4; ++c) dst[c] = ((pixel >> (4*c)) & 15) * 17;
    return;
  }
  const bool rgb565 = format == Packed::RGB565;
  auto expand5 = [](unsigned n) { return uint8_t((n << 3) | (n >> 2)); };
  const unsigned green = (pixel >> 5) & (rgb565 ? 63 : 31);
  dst[0] = expand5(pixel & 31);
  dst[1] = rgb565 ? uint8_t((green << 2) | (green >> 4)) : expand5(green);
  dst[2] = expand5((pixel >> (rgb565 ? 11 : 10)) & 31);
  dst[3] = rgb565 || (pixel & 0x8000) ? 255 : 0;
}

struct AtlasBudget {
  unsigned count = 2;
  uint64_t bytes = 4u << 20;
  // Reserve space for masks and small icon sheets, including their full mip chain.
  bool take_icon(bool alpha, bool mask, unsigned width, unsigned height,
                 unsigned levels, unsigned layers, uint64_t size) {
    const unsigned limit = mask ? 1024 : 256;
    if (!levels || !width || !height || width > limit || height > limit) return false;
    return alpha && layers == 1 && reserve(size);
  }
  bool take(bool alpha_2d, unsigned levels, unsigned layers, uint64_t size) {
    return alpha_2d && levels == 1 && layers == 1 && reserve(size);
  }
  bool reserve(uint64_t size) {
    if (!count || !size || size > bytes) return false;
    --count;
    bytes -= size;
    return true;
  }
};

inline bool abandoned_stream(uint64_t frame, uint64_t last_request, bool done) {
  return done && frame > last_request && frame - last_request > 60;
}

inline void channel(const uint8_t* src, uint8_t* dst, unsigned pitch,
                    unsigned stride, bool signedValues) {
  auto endpoint = [signedValues](int x) {
    if (!signedValues || x < 128) return x;
    return x == 128 ? -127 : x - 256;
  };
  int table[8] = {endpoint(src[0]), endpoint(src[1])};
  int n = table[0] > table[1] ? 7 : 5;
  for (int i = 1; i < n; ++i) {
    int value = (n - i) * table[0] + i * table[1];
    table[i + 1] = (value + (value < 0 ? -n/2 : n/2)) / n;
  }
  if (n == 5) {
    table[6] = signedValues ? -127 : 0;
    table[7] = signedValues ? 127 : 255;
  }
  uint64_t bits = 0;
  for (int i = 0; i < 6; ++i) bits |= uint64_t(src[2+i]) << (8*i);
  for (unsigned y = 0; y < 4; ++y)
    for (unsigned x = 0; x < 4; ++x, bits >>= 3)
      dst[y*pitch + x*stride] = uint8_t(table[bits & 7]);
}

inline void decode(Format f, const uint8_t* src, uint8_t* dst, unsigned pitch) {
  const bool rg = f == Format::BC5 || f == Format::BC5S;
  if (rg || f == Format::BC4 || f == Format::BC4S) {
    bool snorm = f == Format::BC4S || f == Format::BC5S;
    channel(src, dst, pitch, rg ? 2 : 1, snorm);
    if (rg) channel(src+8, dst+1, pitch, 2, snorm);
    return;
  }
  if (f == Format::DXT3A) {
    for (unsigned i = 0; i < 16; ++i)
      dst[(i/4)*pitch + i%4] = ((src[i/2] >> (4*(i%2))) & 15) * 17;
    return;
  }
  const bool bc1 = f == Format::BC1 || f == Format::BC1Packed;
  const auto* color = bc1 ? src : src+8;
  uint8_t palette[4][4] = {};
  unsigned words[2] = {};
  for (int i = 0; i < 2; ++i) {
    unsigned v = words[i] = color[2*i] | (color[2*i+1] << 8);
    unsigned r = v >> 11, g = (v >> 5) & 63, b = v & 31;
    palette[i][0] = (r << 3) | (r >> 2);
    palette[i][1] = (g << 2) | (g >> 4);
    palette[i][2] = (b << 3) | (b >> 2);
    palette[i][3] = 255;
  }
  bool cutout = bc1 && words[0] <= words[1];
  for (int c = 0; c < 4; ++c) {
    int a = palette[0][c], b = palette[1][c];
    palette[2][c] = cutout ? (a+b)/2 : (2*a+b+1)/3;
    if (!cutout) palette[3][c] = (a+2*b+1)/3;
  }
  for (unsigned y = 0; y < 4; ++y) {
    for (unsigned x = 0; x < 4; ++x) {
      if (f == Format::BC1Packed) {
        const auto* c = palette[(color[4+y] >> (2*x)) & 3];
        const uint16_t packed = uint16_t((c[3] ? 0x8000 : 0) | ((c[0] >> 3) << 10) |
                                         ((c[1] >> 3) << 5) | (c[2] >> 3));
        std::memcpy(dst + y*pitch + x*2, &packed, 2);
        continue;
      }
      auto* pixel = dst + y*pitch + x*4;
      std::memcpy(pixel, palette[(color[4+y] >> (2*x)) & 3], 4);
      if (f == Format::BC2)
        pixel[3] = ((src[2*y+x/2] >> (4*(x%2))) & 15) * 17;
    }
  }
  if (f == Format::BC3) channel(src, dst+3, pitch, 4, false);
}
} // namespace prototype_bc
