#ifndef NCE_LZSS_CHAIN_V15_H
#define NCE_LZSS_CHAIN_V15_H
#include <stddef.h>
#include <stdint.h>
#ifdef __cplusplus
extern "C" {
#endif
/* LZSS v14 token stream with bounded multi-position match search. */
int nce_lzss_compress_v15(const uint8_t *input, size_t n,
                          uint8_t **output, size_t *output_size);
int nce_lzss_decompress_v15(const uint8_t *input, size_t n, size_t expected_size,
                            uint8_t **output, size_t *output_size);
void nce_lzss_free_v15(void *ptr);
#ifdef __cplusplus
}
#endif
#endif
