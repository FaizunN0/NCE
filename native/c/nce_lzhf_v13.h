#ifndef NCE_LZHF_V13_H
#define NCE_LZHF_V13_H
#include <stddef.h>
#include <stdint.h>
#ifdef __cplusplus
extern "C" {
#endif
int nce_lzhf_compress_v13(const uint8_t *input, size_t n,
                          uint8_t **output, size_t *output_size);
int nce_lzhf_decompress_v13(const uint8_t *input, size_t n, size_t expected_size,
                            uint8_t **output, size_t *output_size);
void nce_lzhf_free_v13(void *ptr);
#ifdef __cplusplus
}
#endif
#endif
