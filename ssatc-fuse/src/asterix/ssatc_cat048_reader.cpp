#include "ssatc/asterix.h"

#include <algorithm>

ssatc_status ssatc_cat048_reader_init(ssatc_cat048_reader *reader, const uint8_t *block, size_t block_octets) {
    reader->block = block;
    reader->block_octets = block_octets;
    reader->cursor = 0;
    return SSATC_OK;
}

