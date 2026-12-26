#pragma once
#include <cstdint>
#include <cstring>

// Input is one endian-correct guest block. The renderer allocates whole
// 4x4 blocks even for tail mips, then copies only the logical image extent.
namespace prototype_bc {
enum class Format { BC1, BC2, BC3, BC4, BC4S, BC5, BC5S, DXT3A };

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
  const auto* color = f == Format::BC1 ? src : src+8;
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
  bool cutout = f == Format::BC1 && words[0] <= words[1];
  for (int c = 0; c < 4; ++c) {
    int a = palette[0][c], b = palette[1][c];
    palette[2][c] = cutout ? (a+b)/2 : (2*a+b+1)/3;
    if (!cutout) palette[3][c] = (a+2*b+1)/3;
  }
  for (unsigned y = 0; y < 4; ++y) {
    for (unsigned x = 0; x < 4; ++x) {
      auto* pixel = dst + y*pitch + x*4;
      std::memcpy(pixel, palette[(color[4+y] >> (2*x)) & 3], 4);
      if (f == Format::BC2)
        pixel[3] = ((src[2*y+x/2] >> (4*(x%2))) & 15) * 17;
    }
  }
  if (f == Format::BC3) channel(src, dst+3, pitch, 4, false);
}
} // namespace prototype_bc
