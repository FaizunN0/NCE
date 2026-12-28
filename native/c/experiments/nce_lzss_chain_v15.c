#include "../nce_lzss_v14.h"
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#include <limits.h>

#ifndef NCE_LZSS_CHAIN_DEPTH
#define NCE_LZSS_CHAIN_DEPTH 1
#endif
#if NCE_LZSS_CHAIN_DEPTH < 1 || NCE_LZSS_CHAIN_DEPTH > 4096
#error "NCE_LZSS_CHAIN_DEPTH must be between 1 and 4096"
#endif

typedef struct { uint32_t key; int32_t pos; } slot_t;
typedef struct { uint8_t *data; size_t len, cap; } outbuf_t;

static uint32_t key3(const uint8_t *p) {
    return ((uint32_t)p[0] << 16) | ((uint32_t)p[1] << 8) | (uint32_t)p[2];
}
static uint32_t mix32(uint32_t x) {
    x ^= x >> 16; x *= 0x7feb352du;
    x ^= x >> 15; x *= 0x846ca68bu;
    x ^= x >> 16; return x;
}
static int reserve(outbuf_t *b, size_t add) {
    if (add > SIZE_MAX - b->len) return -1;
    size_t need = b->len + add;
    if (need <= b->cap) return 0;
    size_t nc = b->cap ? b->cap : 256;
    while (nc < need) {
        if (nc > SIZE_MAX / 2) { nc = need; break; }
        nc *= 2;
    }
    uint8_t *p = (uint8_t *)realloc(b->data, nc);
    if (!p) return -1;
    b->data = p; b->cap = nc; return 0;
}
static int push_byte(outbuf_t *b, uint8_t v) {
    if (reserve(b, 1)) return -1;
    b->data[b->len++] = v; return 0;
}
static int push_match(outbuf_t *b, uint16_t off, uint8_t lm3) {
    if (reserve(b, 3)) return -1;
    b->data[b->len++] = (uint8_t)(off & 0xffu);
    b->data[b->len++] = (uint8_t)(off >> 8);
    b->data[b->len++] = lm3; return 0;
}
static int table_resize(slot_t **table, size_t *capacity, size_t new_capacity) {
    if (new_capacity > SIZE_MAX / sizeof(slot_t)) return -1;
    slot_t *next = (slot_t *)malloc(new_capacity * sizeof(slot_t));
    if (!next) return -1;
    for (size_t i = 0; i < new_capacity; ++i) next[i].pos = -1;
    for (size_t i = 0; i < *capacity; ++i) {
        if ((*table)[i].pos < 0) continue;
        uint32_t key = (*table)[i].key;
        size_t at = (size_t)mix32(key) & (new_capacity - 1u);
        while (next[at].pos >= 0) at = (at + 1u) & (new_capacity - 1u);
        next[at] = (*table)[i];
    }
    free(*table); *table = next; *capacity = new_capacity; return 0;
}
static int table_get(slot_t *table, size_t capacity, uint32_t key) {
    size_t at = (size_t)mix32(key) & (capacity - 1u);
    while (table[at].pos >= 0) {
        if (table[at].key == key) return table[at].pos;
        at = (at + 1u) & (capacity - 1u);
    }
    return -1;
}
static int table_set(slot_t **table, size_t *capacity, size_t *used,
                     uint16_t *previous_delta, uint32_t key, uint32_t pos) {
    size_t at = (size_t)mix32(key) & (*capacity - 1u);
    while ((*table)[at].pos >= 0) {
        if ((*table)[at].key == key) {
            uint32_t previous = (uint32_t)(*table)[at].pos;
            uint32_t distance = pos - previous;
            previous_delta[pos] = (distance > 0u && distance <= UINT16_MAX)
                ? (uint16_t)distance : 0u;
            (*table)[at].pos = (int32_t)pos;
            return 0;
        }
        at = (at + 1u) & (*capacity - 1u);
    }
    if ((*used + 1u) * 10u > (*capacity) * 7u) {
        if (*capacity > SIZE_MAX / 2u ||
            table_resize(table, capacity, *capacity * 2u)) return -1;
        at = (size_t)mix32(key) & (*capacity - 1u);
        while ((*table)[at].pos >= 0) at = (at + 1u) & (*capacity - 1u);
    }
    previous_delta[pos] = 0u;
    (*table)[at].key = key;
    (*table)[at].pos = (int32_t)pos;
    (*used)++;
    return 0;
}

int nce_lzss_compress_v15(const uint8_t *input, size_t n,
                          uint8_t **output, size_t *output_size) {
    if ((!input && n) || !output || !output_size) return -1;
    *output = NULL; *output_size = 0;
    if (n > INT32_MAX) return -2;
    if (n < 4) {
        uint8_t *copy = (uint8_t *)malloc(n ? n : 1u);
        if (!copy) return -3;
        if (n) memcpy(copy, input, n);
        *output = copy; *output_size = n; return 0;
    }

    size_t capacity = 1024, used = 0;
    slot_t *table = (slot_t *)malloc(capacity * sizeof(slot_t));
    uint16_t *previous_delta = (uint16_t *)calloc(n ? n : 1u, sizeof(uint16_t));
    if (!table || !previous_delta) {
        free(table);
        free(previous_delta);
        return -3;
    }
    for (size_t i = 0; i < capacity; ++i) table[i].pos = -1;
    outbuf_t out = {NULL, 0, 0};
    size_t pos = 0;
    while (pos < n) {
        size_t flag_at = out.len;
        if (push_byte(&out, 0)) goto oom;
        uint8_t flags = 0;
        for (unsigned bit = 0; bit < 8u; ++bit) {
            if (pos >= n) break;
            size_t best_len = 0;
            uint32_t best_off = 0;
            if (pos + 3u < n) {
                uint32_t key = key3(input + pos);
                int32_t candidate = table_get(table, capacity, key);
                size_t max_len = n - pos;
                if (max_len > 258u) max_len = 258u;
                unsigned searched = 0u;
                while (candidate >= 0 && searched < NCE_LZSS_CHAIN_DEPTH) {
                    size_t off = pos - (size_t)candidate;
                    if (off == 0u || off > 65535u) break;
                    size_t ln = 3u;
                    while (ln < max_len &&
                           input[pos + ln] == input[pos + ln - off]) ln++;
                    if (ln > best_len && ln >= 4u) {
                        best_len = ln;
                        best_off = (uint32_t)off;
                        if (best_len == max_len) break;
                    }
                    searched++;
                    uint16_t back = previous_delta[(size_t)candidate];
                    if (back == 0u) break;
                    candidate -= (int32_t)back;
                }
            }
            if (best_len) {
                flags |= (uint8_t)(1u << bit);
                if (push_match(&out, (uint16_t)best_off, (uint8_t)(best_len - 3u))) goto oom;
                size_t end = pos + best_len;
                size_t j = pos, stop = end < n - 2u ? end : n - 2u;
                while (j < stop) {
                    if (table_set(&table, &capacity, &used, previous_delta,
                                  key3(input + j), (uint32_t)j)) goto oom;
                    j++;
                }
                pos = end;
            } else {
                if (push_byte(&out, input[pos])) goto oom;
                if (pos + 2u < n) {
                    if (table_set(&table, &capacity, &used, previous_delta,
                                  key3(input + pos), (uint32_t)pos)) goto oom;
                }
                pos++;
            }
        }
        out.data[flag_at] = flags;
    }
    free(table);
    free(previous_delta);
    *output = out.data; *output_size = out.len; return 0;
oom:
    free(table);
    free(previous_delta);
    free(out.data);
    return -3;
}

int nce_lzss_decompress_v15(const uint8_t *input, size_t n, size_t expected_size,
                            uint8_t **output, size_t *output_size) {
    if ((!input && n) || !output || !output_size) return -1;
    *output = NULL; *output_size = 0;
    if (expected_size < 4u) {
        if (n != expected_size) return -6;
        uint8_t *copy = (uint8_t *)malloc(expected_size ? expected_size : 1u);
        if (!copy) return -3;
        if (expected_size) memcpy(copy, input, expected_size);
        *output = copy; *output_size = expected_size; return 0;
    }
    uint8_t *out = (uint8_t *)malloc(expected_size ? expected_size : 1u);
    if (!out) return -3;
    size_t i = 0, op = 0;
    while (i < n && op < expected_size) {
        uint8_t flags = input[i++];
        for (unsigned bit = 0; bit < 8u && op < expected_size; ++bit) {
            if (flags & (uint8_t)(1u << bit)) {
                if (i + 3u > n) { free(out); return -4; }
                uint16_t off = (uint16_t)((uint16_t)input[i] | ((uint16_t)input[i+1u] << 8));
                uint8_t lm3 = input[i+2u]; i += 3u;
                size_t len = (size_t)lm3 + 3u;
                if (off == 0 || (size_t)off > op || len > expected_size - op) {
                    free(out); return -5;
                }
                for (size_t k = 0; k < len; ++k) out[op + k] = out[op + k - off];
                op += len;
            } else {
                if (i >= n) { free(out); return -4; }
                out[op++] = input[i++];
            }
        }
    }
    if (op != expected_size || i != n) { free(out); return -6; }
    *output = out; *output_size = op; return 0;
}

void nce_lzss_free_v15(void *ptr) { free(ptr); }
