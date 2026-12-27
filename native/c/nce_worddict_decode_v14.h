#ifndef NCE_WORDDICT_DECODE_V14_H
#define NCE_WORDDICT_DECODE_V14_H
#include <stddef.h>
#include <stdint.h>
#ifdef __cplusplus
extern "C" {
#endif
/* Decode the canonical NWD1 intermediate used inside NCB1.
 * Returns 0 on success, 1 on malformed input, -1 on invalid arguments,
 * and -2 on allocation failure. The caller frees output with free().
 */
int nce_worddict_decode_intermediate_v14(const uint8_t *input, size_t input_size,
                                         size_t expected_size,
                                         uint8_t **output, size_t *output_size);
void nce_worddict_decode_free_v14(void *ptr);
#ifdef __cplusplus
}
#endif
#endif
