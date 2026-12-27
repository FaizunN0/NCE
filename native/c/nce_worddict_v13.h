#ifndef NCE_WORDDICT_V13_H
#define NCE_WORDDICT_V13_H
#include <stddef.h>
#include <stdint.h>
#ifdef __cplusplus
extern "C" {
#endif
/* Returns 0 when a dictionary transform is produced, 1 when not applicable, <0 on error. */
int nce_worddict_prepare_v13(const uint8_t *input, size_t input_size,
                             uint8_t **prefix, size_t *prefix_size,
                             uint8_t **transformed, size_t *transformed_size);
void nce_worddict_free_v13(void *ptr);
#ifdef __cplusplus
}
#endif
#endif
