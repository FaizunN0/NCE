#ifndef NCE_BMTF_MEMORY_V14_H
#define NCE_BMTF_MEMORY_V14_H
#include <stddef.h>
#include <stdint.h>
#ifdef __cplusplus
extern "C" {
#endif
/* BMTF v14 preserves NBM1/v13 output while reusing the rank scratch array. */
int nce_bmtf_transform_v14(const uint8_t *input, size_t input_size,
                           uint8_t **prefix, size_t *prefix_size,
                           uint8_t **transformed, size_t *transformed_size);
int nce_bmtf_inverse_v14(const uint8_t *transformed, size_t transformed_size,
                         size_t raw_size, uint32_t primary,
                         uint8_t **output, size_t *output_size);
void nce_bmtf_free_v14(void *ptr);
#ifdef __cplusplus
}
#endif
#endif
