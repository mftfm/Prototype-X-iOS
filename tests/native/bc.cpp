#include "PrototypeBC.h"
#include <cassert>
#include <algorithm>
using namespace prototype_bc;

int main() {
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
}
