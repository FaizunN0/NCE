#include "nce_worddict_decode_v14.h"
#include <stdlib.h>
#include <string.h>
#include <stdint.h>

static uint16_t read_u16le(const uint8_t *p) {
    return (uint16_t)((uint16_t)p[0] | ((uint16_t)p[1] << 8));
}
static uint32_t read_u32le(const uint8_t *p) {
    return (uint32_t)p[0] | ((uint32_t)p[1] << 8) |
           ((uint32_t)p[2] << 16) | ((uint32_t)p[3] << 24);
}
int nce_worddict_decode_intermediate_v14(const uint8_t *input, size_t input_size,
                                         size_t expected_size,
                                         uint8_t **output, size_t *output_size) {
    if ((!input && input_size) || !output || !output_size) return -1;
    *output = NULL; *output_size = 0;
    if (input_size < 10 || memcmp(input, "NWD1", 4) != 0) return 1;
    uint16_t count = read_u16le(input + 4);
    if (count > 255) return 1;
    size_t pos = 6;
    const uint8_t *words[255];
    uint16_t lengths[255];
    for (uint16_t i = 0; i < count; ++i) {
        if (input_size - pos < 2) return 1;
        uint16_t n = read_u16le(input + pos); pos += 2;
        if (n < 4 || (size_t)n > input_size - pos) return 1;
        words[i] = input + pos; lengths[i] = n; pos += n;
    }
    if (input_size - pos < 4) return 1;
    uint32_t transformed_size = read_u32le(input + pos); pos += 4;
    if ((size_t)transformed_size != input_size - pos) return 1;
    if (expected_size > 4u * 1024u * 1024u) return 1;
    uint8_t *out = (uint8_t *)malloc(expected_size ? expected_size : 1);
    if (!out) return -2;
    size_t ip = pos, op = 0;
    while (ip < input_size) {
        uint8_t b = input[ip++];
        if (b == 0xFF) {
            if (ip >= input_size) { free(out); return 1; }
            uint8_t id = input[ip++];
            if ((uint16_t)id >= count) { free(out); return 1; }
            size_t n = lengths[id];
            if (n > expected_size - op) { free(out); return 1; }
            memcpy(out + op, words[id], n); op += n;
        } else {
            if (op >= expected_size) { free(out); return 1; }
            out[op++] = b;
        }
    }
    if (op != expected_size) { free(out); return 1; }
    *output = out; *output_size = op; return 0;
}
void nce_worddict_decode_free_v14(void *ptr) { free(ptr); }
