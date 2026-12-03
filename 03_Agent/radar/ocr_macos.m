#import <Foundation/Foundation.h>
#import <ImageIO/ImageIO.h>
#import <Vision/Vision.h>

int main(int argc, const char *argv[]) {
    @autoreleasepool {
        if (argc != 2) return 2;
        NSURL *image = [NSURL fileURLWithPath:[NSString stringWithUTF8String:argv[1]]];
        CGImageSourceRef source = CGImageSourceCreateWithURL((__bridge CFURLRef)image, NULL);
        if (!source) return 1;
        NSDictionary *metadata = CFBridgingRelease(CGImageSourceCopyPropertiesAtIndex(source, 0, NULL));
        CFRelease(source);
        NSUInteger width = [metadata[(__bridge NSString *)kCGImagePropertyPixelWidth] unsignedIntegerValue];
        NSUInteger height = [metadata[(__bridge NSString *)kCGImagePropertyPixelHeight] unsignedIntegerValue];
        if (!width || !height || width > 6000 || height > 6000) return 1;
        VNRecognizeTextRequest *request = [[VNRecognizeTextRequest alloc] init];
        request.recognitionLevel = VNRequestTextRecognitionLevelAccurate;
        request.recognitionLanguages = @[@"es-ES", @"en-US"];
        VNImageRequestHandler *handler = [[VNImageRequestHandler alloc] initWithURL:image options:@{}];
        if (![handler performRequests:@[request] error:NULL]) return 1;

        NSMutableArray *lines = [NSMutableArray array];
        for (VNRecognizedTextObservation *line in request.results) {
            VNRecognizedText *recognized = [[line topCandidates:1] firstObject];
            if (!recognized.string.length) continue;
            CGRect box = line.boundingBox;
            [lines addObject:@{@"text": recognized.string, @"confidence": @(recognized.confidence),
                               @"box": @[@(box.origin.x), @(box.origin.y), @(box.size.width), @(box.size.height)]}];
        }
        NSData *json = [NSJSONSerialization dataWithJSONObject:lines options:0 error:NULL];
        if (!json) return 1;
        return fwrite(json.bytes, 1, json.length, stdout) == json.length ? 0 : 1;
    }
}
