// macOS only. The PDF arrives on stdin and never goes to a direct print queue.
#import <AppKit/AppKit.h>
#import <PDFKit/PDFKit.h>

int main(int argc, const char *argv[]) {
    @autoreleasepool {
        if (argc != 2) return 2;
        NSData *bytes = [NSFileHandle.fileHandleWithStandardInput readDataToEndOfFile];
        [NSApplication sharedApplication];
        [NSApp setActivationPolicy:NSApplicationActivationPolicyRegular];
        [NSApp finishLaunching];
        PDFDocument *document = [[PDFDocument alloc] initWithData:bytes];
        if (!document || !document.pageCount || document.isLocked) return 3;
        NSPrintInfo *info = [NSPrintInfo.sharedPrintInfo copy];
        NSPrintOperation *op = [document printOperationForPrintInfo:info
            scalingMode:kPDFPrintPageScaleDownToFit autoRotate:YES];
        if (!op) return 4;
        op.jobTitle = [NSString stringWithUTF8String:argv[1]];
        op.showsPrintPanel = YES;
        op.printPanel.options |= NSPrintPanelShowsPreview | NSPrintPanelShowsPageRange
            | NSPrintPanelShowsCopies | NSPrintPanelShowsPaperSize;
        [NSApp activateIgnoringOtherApps:YES];
        BOOL completed = [op runOperation];
        return completed ? 0 : 1;
    }
}
