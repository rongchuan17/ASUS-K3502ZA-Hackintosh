#import <AppKit/AppKit.h>
#import <AVFoundation/AVFoundation.h>
#import <CoreImage/CoreImage.h>
#import <Metal/Metal.h>

@interface CameraCheck : NSObject <NSApplicationDelegate, AVCaptureVideoDataOutputSampleBufferDelegate>
@property AVCaptureSession *session;
@property CIContext *cpu;
@property CIContext *gpu;
@property NSWindow *window;
@property NSTextField *label;
@property NSImageView *cpuView;
@property NSImageView *gpuView;
@property NSUInteger frames;
@property NSUInteger tested;
@property NSUInteger differingFrames;
@property NSUInteger darkFrames;
@property unsigned maximumDifference;
@property CFTimeInterval lastSample;
@property FILE *report;
@end

@implementation CameraCheck
- (void)finish:(NSString *)reason {
    [self.session stopRunning];
    fprintf(self.report, "FINISH %s frames=%lu tested=%lu differing=%lu dark=%lu maxDifference=%u\n",
        reason.UTF8String, self.frames, self.tested, self.differingFrames, self.darkFrames, self.maximumDifference);
    fflush(self.report);
    [NSApp terminate:nil];
}
- (void)applicationDidFinishLaunching:(NSNotification *)notification {
    (void)notification;
    NSString *reportPath = [NSBundle.mainBundle.bundlePath.stringByDeletingLastPathComponent
        stringByAppendingPathComponent:@"camera-compare.log"];
    self.report = fopen(reportPath.fileSystemRepresentation, "a");
    if (!self.report) { [NSApp terminate:nil]; return; }
    fprintf(self.report, "\nSTART %s\n", NSDate.date.description.UTF8String);
    fflush(self.report);
    self.window = [[NSWindow alloc] initWithContentRect:NSMakeRect(0, 0, 980, 380)
        styleMask:NSWindowStyleMaskTitled | NSWindowStyleMaskClosable backing:NSBackingStoreBuffered defer:NO];
    self.window.title = @"摄像头帧诊断";
    self.label = [NSTextField labelWithString:@"正在检查摄像头帧。仅保存统计，约 45 秒后结束。"];
    self.label.frame = NSMakeRect(20, 5, 940, 42);
    self.label.lineBreakMode = NSLineBreakByWordWrapping;
    [self.window.contentView addSubview:self.label];
    self.cpuView = [[NSImageView alloc] initWithFrame:NSMakeRect(10, 55, 475, 285)];
    self.gpuView = [[NSImageView alloc] initWithFrame:NSMakeRect(495, 55, 475, 285)];
    [self.window.contentView addSubview:self.cpuView];
    [self.window.contentView addSubview:self.gpuView];
    NSTextField *cpuTitle = [NSTextField labelWithString:@"同帧 CPU 转换"];
    cpuTitle.frame = NSMakeRect(10, 350, 475, 20);
    NSTextField *gpuTitle = [NSTextField labelWithString:@"同帧显卡转换"];
    gpuTitle.frame = NSMakeRect(495, 350, 475, 20);
    [self.window.contentView addSubview:cpuTitle];
    [self.window.contentView addSubview:gpuTitle];
    [self.window center];
    [self.window makeKeyAndOrderFront:nil];
    [NSApp activateIgnoringOtherApps:YES];
    [AVCaptureDevice requestAccessForMediaType:AVMediaTypeVideo completionHandler:^(BOOL granted) {
        dispatch_async(dispatch_get_main_queue(), ^{
            if (!granted) { [self finish:@"camera access unavailable"]; return; }
            [self startCapture];
        });
    }];
}
- (BOOL)applicationShouldTerminateAfterLastWindowClosed:(NSApplication *)sender {
    (void)sender;
    return YES;
}
- (void)startCapture {
    AVCaptureDeviceDiscoverySession *discovery = [AVCaptureDeviceDiscoverySession
        discoverySessionWithDeviceTypes:@[AVCaptureDeviceTypeExternal] mediaType:AVMediaTypeVideo
        position:AVCaptureDevicePositionUnspecified];
    AVCaptureDevice *device = nil;
    for (AVCaptureDevice *candidate in discovery.devices) {
        if ([candidate.uniqueID containsString:@"13d35463"]) { device = candidate; break; }
    }
    if (!device) { [self finish:@"built-in UVC camera not found"]; return; }
    NSError *error = nil;
    AVCaptureDeviceInput *input = [AVCaptureDeviceInput deviceInputWithDevice:device error:&error];
    if (!input) {
        fprintf(self.report, "INPUT ERROR %s\n", error.description.UTF8String);
        [self finish:@"input failed"]; return;
    }
    id<MTLDevice> metalDevice = MTLCreateSystemDefaultDevice();
    self.cpu = [CIContext contextWithOptions:@{kCIContextUseSoftwareRenderer:@YES}];
    self.gpu = [CIContext contextWithMTLCommandQueue:[metalDevice newCommandQueue]
        options:@{kCIContextUseSoftwareRenderer:@NO, kCIContextCacheIntermediates:@NO}];
    if (!self.cpu || !self.gpu) { [self finish:@"image contexts unavailable"]; return; }
    self.session = [AVCaptureSession new];
    self.session.sessionPreset = AVCaptureSessionPreset1280x720;
    if (![self.session canAddInput:input]) { [self finish:@"camera input unavailable"]; return; }
    [self.session addInput:input];
    AVCaptureVideoDataOutput *output = [AVCaptureVideoDataOutput new];
    output.alwaysDiscardsLateVideoFrames = YES;
    output.videoSettings = @{(NSString *)kCVPixelBufferPixelFormatTypeKey:
        @(kCVPixelFormatType_420YpCbCr8BiPlanarVideoRange)};
    [output setSampleBufferDelegate:self queue:dispatch_queue_create("camera.frame.comparison", DISPATCH_QUEUE_SERIAL)];
    if (![self.session canAddOutput:output]) { [self finish:@"video output unavailable"]; return; }
    [self.session addOutput:output];
    fprintf(self.report, "DEVICE %s ID %s GPU %s\n", device.localizedName.UTF8String,
        device.uniqueID.UTF8String, metalDevice.name.UTF8String);
    fflush(self.report);
    dispatch_async(dispatch_get_global_queue(QOS_CLASS_USER_INITIATED, 0), ^{
        [self.session startRunning];
        dispatch_after(dispatch_time(DISPATCH_TIME_NOW, 45 * NSEC_PER_SEC),
            dispatch_get_main_queue(), ^{ [self finish:@"completed"]; });
    });
}
- (void)captureOutput:(AVCaptureOutput *)output didOutputSampleBuffer:(CMSampleBufferRef)sample
    fromConnection:(AVCaptureConnection *)connection {
    (void)output; (void)connection;
    self.frames += 1;
    CFTimeInterval now = CACurrentMediaTime();
    if (now - self.lastSample < 0.16) return;
    self.lastSample = now;
    CVPixelBufferRef buffer = CMSampleBufferGetImageBuffer(sample);
    if (!buffer) return;
    @autoreleasepool {
        size_t width = CVPixelBufferGetWidth(buffer);
        size_t height = CVPixelBufferGetHeight(buffer);
        size_t stride = width * 4;
        NSMutableData *reference = [NSMutableData dataWithLength:stride * height];
        NSMutableData *candidate = [NSMutableData dataWithLength:reference.length];
        CIImage *image = [CIImage imageWithCVPixelBuffer:buffer];
        CGFloat scale = self.tested % 2 ? 0.65 : 1.25;
        CGAffineTransform mirror = CGAffineTransformMake(-1, 0, 0, 1, width, 0);
        image = [image imageByApplyingTransform:mirror];
        image = [image imageByApplyingTransform:CGAffineTransformMakeScale(scale, scale)
            highQualityDownsample:YES];
        image = [image imageByApplyingTransform:CGAffineTransformMakeScale(1 / scale, 1 / scale)
            highQualityDownsample:YES];
        image = [image imageByCroppingToRect:CGRectMake(0, 0, width, height)];
        CGColorSpaceRef colorSpace = CGColorSpaceCreateWithName(kCGColorSpaceSRGB);
        [self.cpu render:image toBitmap:reference.mutableBytes rowBytes:stride
            bounds:image.extent format:kCIFormatBGRA8 colorSpace:colorSpace];
        [self.gpu render:image toBitmap:candidate.mutableBytes rowBytes:stride
            bounds:image.extent format:kCIFormatBGRA8 colorSpace:colorSpace];
        CGColorSpaceRelease(colorSpace);
        const uint8_t *cpu = reference.bytes;
        const uint8_t *gpu = candidate.bytes;
        unsigned maximum = 0;
        size_t differentPixels = 0;
        size_t darkCpu = 0;
        size_t darkGpu = 0;
        for (size_t y = 0; y < height; y += 2) {
            for (size_t x = 0; x < width; x += 2) {
                size_t offset = y * stride + x * 4;
                unsigned difference = 0;
                for (size_t channel = 0; channel < 3; ++channel) {
                    difference = MAX(difference, (unsigned)abs(cpu[offset + channel] - gpu[offset + channel]));
                }
                maximum = MAX(maximum, difference);
                differentPixels += difference > 20;
                darkCpu += cpu[offset] < 12 && cpu[offset + 1] < 12 && cpu[offset + 2] < 12;
                darkGpu += gpu[offset] < 12 && gpu[offset + 1] < 12 && gpu[offset + 2] < 12;
            }
        }
        self.tested += 1;
        self.differingFrames += differentPixels > 100;
        self.darkFrames += darkGpu > darkCpu + 100;
        self.maximumDifference = MAX(self.maximumDifference, maximum);
        if (self.tested == 1 || self.tested % 30 == 0 || differentPixels > 100) {
            fprintf(self.report, "FRAME %lu %zux%zu max=%u pixelsDifference=%zu darkCPU=%zu darkGPU=%zu\n",
                self.tested, width, height, maximum, differentPixels, darkCpu, darkGpu);
            fflush(self.report);
        }
        if (self.tested % 3 == 0) {
            NSMutableArray<NSImage *> *views = [NSMutableArray new];
            for (NSData *pixels in @[reference, candidate]) {
                NSBitmapImageRep *bitmap = [[NSBitmapImageRep alloc] initWithBitmapDataPlanes:NULL
                    pixelsWide:(NSInteger)width pixelsHigh:(NSInteger)height bitsPerSample:8
                    samplesPerPixel:4 hasAlpha:YES isPlanar:NO colorSpaceName:NSDeviceRGBColorSpace
                    bitmapFormat:NSBitmapFormatAlphaFirst | NSBitmapFormatThirtyTwoBitLittleEndian
                    bytesPerRow:(NSInteger)stride bitsPerPixel:32];
                memcpy(bitmap.bitmapData, pixels.bytes, pixels.length);
                NSImage *preview = [[NSImage alloc] initWithSize:NSMakeSize(width, height)];
                [preview addRepresentation:bitmap];
                [views addObject:preview];
            }
            dispatch_async(dispatch_get_main_queue(), ^{
                self.cpuView.image = views[0];
                self.gpuView.image = views[1];
            });
        }
        if (self.tested % 15 == 0) {
            NSString *message = [NSString stringWithFormat:@"已检查 %lu 帧，明显转换差异 %lu 帧。\n测试仅保存统计。",
                self.tested, self.differingFrames];
            dispatch_async(dispatch_get_main_queue(), ^{ self.label.stringValue = message; });
        }
    }
}
@end

int main(int argc, const char *argv[]) {
    (void)argc; (void)argv;
    @autoreleasepool {
        NSApplication *application = NSApplication.sharedApplication;
        CameraCheck *delegate = [CameraCheck new];
        application.delegate = delegate;
        [application setActivationPolicy:NSApplicationActivationPolicyRegular];
        [application run];
    }
    return 0;
}
