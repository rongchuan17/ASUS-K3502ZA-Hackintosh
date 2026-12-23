#import <Foundation/Foundation.h>
#import <IOKit/IOKitLib.h>
#import <CommonCrypto/CommonDigest.h>

int main(void) {
    @autoreleasepool {
        NSMutableDictionary *report=[NSMutableDictionary dictionary];
        io_service_t expert=IOServiceGetMatchingService(kIOMainPortDefault,IOServiceMatching("AppleACPIPlatformExpert"));
        if (!expert) return 2;
        CFTypeRef value=IORegistryEntryCreateCFProperty(expert,CFSTR("ACPI Tables"),kCFAllocatorDefault,0);
        IOObjectRelease(expert);
        id tables=value ? CFBridgingRelease(value) : nil;
        NSData *dsdt=[tables isKindOfClass:NSDictionary.class] ? tables[@"DSDT"] : nil;
        if (![dsdt isKindOfClass:NSData.class]) return 3;
        unsigned char digest[CC_SHA256_DIGEST_LENGTH];
        CC_SHA256(dsdt.bytes,(CC_LONG)dsdt.length,digest);
        NSMutableString *hex=[NSMutableString string];
        for (unsigned i=0;i<sizeof(digest);++i) [hex appendFormat:@"%02x",digest[i]];
        report[@"dsdt_sha256"]=hex;
        report[@"dsdt_length"]=@(dsdt.length);
        report[@"dsdt_matches_candidate"]=@([hex isEqualToString:@"df92e4deee266115e97b23df218a38738a9fe505b4dac68c559704e20e32ca3b"]);
        for (NSString *name in @[@"ATKD",@"EC0",@"PS2K"]) {
            NSString *path=[@"IOService:/AppleACPIPlatformExpert/" stringByAppendingString:name];
            io_registry_entry_t entry=IORegistryEntryFromPath(kIOMainPortDefault,path.UTF8String);
            report[[name stringByAppendingString:@"_service_path_exists"]]=@(entry!=0);
            if (entry) IOObjectRelease(entry);
        }
        report[@"evaluated_aml"]=@NO;
        NSData *json=[NSJSONSerialization dataWithJSONObject:report options:NSJSONWritingPrettyPrinted|NSJSONWritingSortedKeys error:nil];
        fwrite(json.bytes,1,json.length,stdout); putchar('\n');
        return [report[@"dsdt_matches_candidate"] boolValue] && [report[@"ATKD_service_path_exists"] boolValue] ? 0 : 4;
    }
}
