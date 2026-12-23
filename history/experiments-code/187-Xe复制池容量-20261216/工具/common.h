#import <Foundation/Foundation.h>
#import <Metal/Metal.h>
#import <objc/runtime.h>
#import <objc/message.h>
#import <os/lock.h>
#include <assert.h>
#include <time.h>
#define LOG(...) ((void)0)
static int g_xe_verbose;
#include INPUT
