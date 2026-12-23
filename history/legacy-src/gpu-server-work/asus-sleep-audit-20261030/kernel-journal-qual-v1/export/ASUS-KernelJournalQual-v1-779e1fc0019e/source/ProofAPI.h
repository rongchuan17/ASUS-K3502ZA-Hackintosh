#ifndef ASUS_PROOF_API_H
#define ASUS_PROOF_API_H
#include <stdint.h>
#include <stddef.h>
#ifdef __cplusplus
extern "C" {
#endif
void asus_proof_fill(void *owned_page);
void asus_proof_descriptor(void *out64, uint64_t address, uint32_t cache_line);
int asus_proof_uuid(const char *text, size_t length, uint8_t out[16]);
int asus_proof_range(uint64_t physical, uint64_t segment_length, uint64_t tail_physical,
                     uint64_t tail_length, uintptr_t virtual_address, uint64_t capacity);
#ifdef __cplusplus
}
#endif
#endif
