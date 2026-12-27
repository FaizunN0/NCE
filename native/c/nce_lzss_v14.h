#ifndef NCE_LZSS_V14_H
#define NCE_LZSS_V14_H
#include <stddef.h>
#include <stdint.h>
#ifdef __cplusplus
extern "C" {
#endif
/* Byte-for-byte compatible with nce_engine_v13.lzss_compress(). */
int nce_lzss_compress_v14(const uint8_t *input, size_t n,
                          uint8_t **output, size_t *output_size);
int nce_lzss_decompress_v14(const uint8_t *input, size_t n, size_t expected_size,
                            uint8_t **output, size_t *output_size);
void nce_lzss_free_v14(void *ptr);
#ifdef __cplusplus
}
#endif
#endif
