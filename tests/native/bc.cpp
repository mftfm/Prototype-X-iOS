#include "PrototypeBC.h"
#include <cassert>
#include <algorithm>
using namespace prototype_bc;

int main() {
  // The guest memory page is aligned. Validate both halves of each swapped
  // word plus tight eight- and sixteen-byte BC destinations with canaries.
  alignas(16) uint8_t guest[32];
  for (unsigned i = 0; i < 32; ++i) guest[i] = uint8_t(i);
  for (unsigned mask = 0; mask != 4; ++mask) {
    for (unsigned bytes : {1u, 2u, 4u, 8u, 16u}) {
      for (unsigned offset : {0u, 1u, 2u, 3u, 4u}) {
        uint8_t scratch[24];
        std::fill_n(scratch, 24, 0xCC);
        copy_guest(scratch+1, guest+offset, bytes, mask);
        for (unsigned i = 0; i < bytes; ++i)
          assert(scratch[1+i] == guest[(offset+i) ^ mask]);
        assert(scratch[0] == 0xCC && scratch[bytes+1] == 0xCC);
      }
    }
  }
  for (unsigned mask = 0; mask < 4; ++mask) {
    uint8_t result[6] = {13, 0, 0, 0, 0, 14};
    white_mask(guest + 6, mask, result + 1);
    assert(result[0] == 13 && result[5] == 14);
    assert(result[1] == 255 && result[2] == 255 && result[3] == 255 && result[4] == (6 ^ mask));
  }
  uint8_t compact[40];
  std::fill_n(compact, 40, 0xCC);
  const uint8_t cutout[] = {31,0,0,248,0xC4,0xC4,0xC4,0xC4};
  decode(Format::BC1Packed, cutout, compact, 10);
  for (int i = 0; i < 40; i += 10) {
    assert(compact[i] == 31 && compact[i+1] == 128);
    assert(compact[i+2] == 0 && compact[i+3] == 252);
    assert(compact[i+6] == 0 && compact[i+7] == 0);
    assert(compact[i+8] == 0xCC && compact[i+9] == 0xCC);
  }
  AtlasBudget movie{3, 2u << 20};
  assert(movie.take(true, 1, 1, 1280*720));
  assert(movie.take(true, 1, 1, 640*360));
  assert(movie.take(true, 1, 1, 640*360));
  assert(!movie.take(true, 1, 1, 640*360));
  uint8_t pixel[4];
  packed_rgba(Packed::RGB565, 0x001f, pixel);
  assert(pixel[0] == 255 && !pixel[1] && !pixel[2] && pixel[3] == 255);
  packed_rgba(Packed::RGB565, 0x07e0, pixel);
  assert(!pixel[0] && pixel[1] == 255 && !pixel[2]);
  packed_rgba(Packed::ARGB1555, 0xfc00, pixel);
  assert(!pixel[0] && !pixel[1] && pixel[2] == 255 && pixel[3] == 255);
  packed_rgba(Packed::ARGB1555, 0x7fff, pixel);
  assert(pixel[0] == 255 && pixel[1] == 255 && pixel[2] == 255 && !pixel[3]);
  packed_rgba(Packed::RGBA4444, 0xF321, pixel);
  assert(pixel[0] == 17 && pixel[1] == 34 && pixel[2] == 51 && pixel[3] == 255);

  AtlasBudget icons{4, 2u << 20};
  assert(!icons.take_icon(true, false, 512, 512, 4, 1, 128));
  assert(!icons.take_icon(true, true, 256, 256, 4, 2, 128));
  assert(!icons.take_icon(false, false, 64, 64, 1, 1, 64));
  assert(icons.take_icon(true, true, 1024, 1024, 4, 1, 1400000));
  assert(icons.take_icon(true, false, 256, 256, 6, 1, 350000));
  assert(!icons.take_icon(true, false, 256, 256, 6, 1, 350000));
  AtlasBudget budget;
  assert(!budget.take(false, 1, 1, 32));
  assert(!budget.take(true, 2, 1, 32));
  assert(!budget.take(true, 1, 2, 32));
  assert(!budget.take(true, 1, 1, (4u<<20)+1));
  assert(budget.take(true, 1, 1, 1u<<20));
  assert(!budget.take(true, 1, 1, 4u<<20));
  assert(budget.take(true, 1, 1, 1u<<20));
  assert(!budget.take(true, 1, 1, 64));
  budget = {};
  assert(budget.take(true, 1, 1, 4u<<20));
  assert(!budget.take(true, 1, 1, 1));
  assert(!abandoned_stream(130, 1, false));
  assert(!abandoned_stream(130, 70, true));
  assert(!abandoned_stream(130, 131, true));
  assert(abandoned_stream(130, 69, true));

  uint8_t block[16] = {};
  uint8_t out[80];
  std::fill_n(out, 80, 0x55);
  block[1] = 0xf8; block[2] = 31; block[4] = 0xe4;
  decode(Format::BC1, block, out, 20);
  assert(out[0] == 255 && out[6] == 255 && out[8] == 170 && out[14] == 170);
  for (int i=0; i<4; ++i) assert(out[20*i+16]==0x55 && out[20*i+19]==0x55);
  block[1] = 0;
  decode(Format::BC1, block, out, 20);
  assert(out[15] == 0 && out[11] == 255);
  std::memcpy(block+8, block, 8);
  block[0] = 0xf1;
  decode(Format::BC2, block, out, 16);
  assert(out[3] == 17 && out[7] == 255 && out[14] == 170);
  decode(Format::DXT3A, block, out, 4);
  assert(out[0] == 17 && out[1] == 255);
  block[0] = 210; block[1] = 0; block[2] = 2;
  decode(Format::BC3, block, out, 16);
  assert(out[3] == 180 && out[7] == 210);
  block[0] = 0; block[1] = 80; block[2] = 6 | (7<<3); block[7] = 7<<5;
  decode(Format::BC4, block, out, 4);
  assert(out[0] == 0 && out[1] == 255 && out[15] == 255);
  block[0] = 128; block[2] = 0;
  decode(Format::BC4S, block, out, 4);
  assert(out[0] == 129 && out[15] == 127);
  block[8] = 42; block[10] = 0;
  decode(Format::BC5, block, out, 8);
  assert(out[0] == 128 && out[1] == 42);
  decode(Format::BC5S, block, out, 8);
  assert(out[0] == 129 && out[1] == 42);

  // A cutout atlas has transparent index 3 only in BC1. BC2 and BC3 get
  // alpha exclusively from their own plane, even with endpoint 0 <= 1.
  std::fill_n(block, 16, 0xff);
  block[8] = block[9] = 0;
  std::fill_n(out, 80, 0x55);
  decode(Format::BC1, block+8, out, 20);
  assert(!out[3] && !out[75] && out[76] == 0x55);
  decode(Format::BC2, block, out, 20);
  assert(out[3] == 255 && out[75] == 255 && out[76] == 0x55);
  decode(Format::BC3, block, out, 20);
  assert(out[3] == 255 && out[75] == 255 && out[76] == 0x55);
}
