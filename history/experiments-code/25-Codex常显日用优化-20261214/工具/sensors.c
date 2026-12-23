#include <mach/mach.h>
#include <IOKit/IOKitLib.h>
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>

// AppleSMC user-client selector 2, layout as used by VirtualSMC's smc tool.
struct SMCRequest {
    uint32_t key;
    uint8_t version[6];
    uint32_t powerLimit[4];
    uint32_t size;
    uint32_t type;
    uint8_t attributes;
    uint8_t padding[3];
    uint8_t result;
    uint8_t status;
    uint8_t command;
    uint32_t index;
    uint8_t bytes[32];
};
_Static_assert(sizeof(struct SMCRequest) == 80, "Unexpected AppleSMC layout");
_Static_assert(offsetof(struct SMCRequest, bytes) == 48, "Unexpected payload offset");

static int send(io_connect_t connection, const struct SMCRequest *request,
                struct SMCRequest *reply) {
    size_t size = sizeof(*reply);
    kern_return_t result = IOConnectCallStructMethod(connection, 2,
        request, sizeof(*request), reply, &size);
    if (result != KERN_SUCCESS || size != sizeof(*reply)) {
        fprintf(stderr, "AppleSMC call failed (0x%08x, %zu bytes)\n", (unsigned)result, size);
        return -1;
    }
    return reply->result;
}

static int read_key(io_connect_t connection, const char *name) {
    struct SMCRequest request = {0}, reply = {0};
    for (unsigned i = 0; i < 4; ++i)
        request.key = (request.key << 8) | (uint8_t)name[i];
    request.command = 9;  // Read key information.
    int status = send(connection, &request, &reply);
    if (status != 0) {
        printf("%.4s unavailable (%d)\n", name, status);
        return status;
    }
    request.command = 5;  // Read key value.
    request.size = reply.size;
    const uint32_t type = reply.type;
    const uint8_t attributes = reply.attributes;
    if (request.size == 0 || request.size > sizeof(reply.bytes)) return -1;
    status = send(connection, &request, &reply);
    if (status != 0) {
        printf("%.4s unavailable (%d)\n", name, status);
        return status;
    }
    printf("%.4s %c%c%c%c attributes=0x%02x value=", name,
        (char)(type >> 24), (char)(type >> 16), (char)(type >> 8), (char)type, attributes);
    if (type == 0x75693820 && request.size == 1) {
        printf("%u", reply.bytes[0]);
    } else if (type == 0x66706532 && request.size == 2) {
        printf("%.2f RPM", ((reply.bytes[0] << 8) | reply.bytes[1]) / 4.0);
    } else {
        for (unsigned i = 0; i < request.size; ++i) printf("%02x", reply.bytes[i]);
    }
    putchar('\n');
    return 0;
}

int main(void) {
    host_cpu_load_info_data_t cpu; mach_msg_type_number_t cnt=HOST_CPU_LOAD_INFO_COUNT;
    if (host_statistics(mach_host_self(),HOST_CPU_LOAD_INFO,(host_info_t)&cpu,&cnt)==KERN_SUCCESS)printf("cpu %u %u %u %u\n",cpu.cpu_ticks[0],cpu.cpu_ticks[1],cpu.cpu_ticks[2],cpu.cpu_ticks[3]);
    io_service_t service = IOServiceGetMatchingService(kIOMainPortDefault, IOServiceMatching("AppleSMC"));
    if (!service) {
        fputs("AppleSMC service not found\n", stderr);
        return 1;
    }
    io_connect_t connection = IO_OBJECT_NULL;
    kern_return_t status = IOServiceOpen(service, mach_task_self(), 0, &connection);
    IOObjectRelease(service);
    if (status != KERN_SUCCESS) {
        fprintf(stderr, "AppleSMC open failed (0x%08x)\n", (unsigned)status);
        return 1;
    }
    const char *keys[] = {"F0Ac","TC0P","TC0D","TCXC","PCPC","PCPT","PCPG","PCPR","PCGT","PCGC","PC0R","PC0C","PC0G","PC0D","PC0T","PCIC","PCUT","PSTR","CPUF","FRC0","FRC1"};
    int result = 0;
    for (unsigned i = 0; i < sizeof(keys) / sizeof(keys[0]); ++i) {
        const int read_result = read_key(connection, keys[i]);
        if (read_result < 0 || (i < 4 && read_result != 0)) result = 1;
    }
    IOServiceClose(connection);
    return result;
}
