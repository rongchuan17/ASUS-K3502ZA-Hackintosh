#pragma once
#include <stdint.h>
#include <stddef.h>
#ifdef __cplusplus
extern "C" {
#endif
#define JR_PAGE 4096u
#define JR_CAPACITY 50u
#define JR_UNKNOWN 0xffffffffu
enum { JR_READY=1,JR_ARMED=2,JR_CANCELLED=3,JR_SLEEP_ENTRY=10,JR_IDLE_ENTRY=11,
       JR_CALLBACK_ENTRY=20,JR_RTC_ENTRY=21,JR_RTC_RETURN=22,
       JR_LEGACY_ENTRY=30,JR_LEGACY_RETURN=31,JR_PM1A_ENTRY=40,JR_PM1A_RETURN=41,
       JR_PM1B_ENTRY=42,JR_PM1B_RETURN=43,JR_EXTENDED_ENTRY=50,JR_EXTENDED_RETURN=51,
       JR_EXTWRITE_ENTRY=52,JR_EXTWRITE_RETURN=53,JR_CALLBACK_RETURN=60,
       JR_SLEEP_RETURN=70,JR_IDLE_RETURN=71,JR_FAULT=255 };
typedef struct __attribute__((packed)) {
    uint8_t magic[8];uint32_t version,size;uint8_t case_id[16],boot[16],generation[16];
    uint32_t record_size,capacity,crc,commit;
} JRHeader;
typedef struct __attribute__((packed)) {
    uint8_t case_id[16],boot[16],generation[16];uint64_t sequence;
    uint32_t event,state;uint64_t aux;uint32_t crc,commit;
} JRRecord;
typedef void (*JRFlush)(void *context,void *owned_address,size_t bytes);
typedef struct {
    uint8_t *page;JRHeader header;JRFlush flush;void *context;
    uint32_t next,busy,dropped,pending,fault;
} JRWriter;
int jr_uuid(const char *text,size_t length,uint8_t out[16]);
int jr_header_valid(const JRHeader *h,const uint8_t id[16]);
int jr_init(JRWriter *w,void *owned_page,const uint8_t id[16],const uint8_t boot[16],
            const uint8_t generation[16],JRFlush flush,void *context);
int jr_append(JRWriter *w,uint32_t event,uint32_t state,uint64_t aux);
uint32_t jr_crc(const void *bytes,size_t length);
#ifdef __cplusplus
}
static_assert(sizeof(JRHeader)==80 && sizeof(JRRecord)==80,"journal ABI");
#else
_Static_assert(sizeof(JRHeader)==80 && sizeof(JRRecord)==80,"journal ABI");
#endif
