#import <Cocoa/Cocoa.h>
#import <UniformTypeIdentifiers/UniformTypeIdentifiers.h>
#include <errno.h>
#include <string.h>
#include <unistd.h>

// Keep the empty window on AppKit's event loop. Load the review runtime only
// after a file has been selected, replacing this process rather than forking.
@interface CorpusLauncher : NSObject <NSApplicationDelegate>
@property(strong) NSWindow *window;
@property(strong) NSDictionary *strings;
@property(strong) NSArray<NSString *> *languages;
@property(strong) NSURL *settings;
@property NSInteger language;
@property(strong) NSTextField *hint;
@property(strong) NSTextField *languageLabel;
@property(strong) NSButton *openButton;
@property(strong) NSButton *referenceButton;
@property(strong) NSMenuItem *fileItem;
@property(strong) NSMenuItem *openItem;
@property(strong) NSMenuItem *quitItem;
@end

@implementation CorpusLauncher
- (NSString *)tr:(NSString *)key {
    NSArray *row = self.strings[key];
    return row && self.language < (NSInteger)row.count ? row[self.language] : key;
}
- (void)translate {
    self.languageLabel.stringValue = [self tr:@"UI language"];
    self.hint.stringValue = [self tr:@"Select a .tok, .conllu, .doc, .docx or .txt file."];
    self.openButton.title = [self tr:@"Open corpus…"];
    self.referenceButton.title = [self tr:@"Reference"];
    self.fileItem.submenu.title = [self tr:@"File"];
    self.fileItem.title = [self tr:@"File"];
    self.openItem.title = self.openButton.title;
    self.quitItem.title = [self tr:@"Quit Chinese Review"];
}
- (void)changeLanguage:(NSPopUpButton *)sender {
    self.language = sender.indexOfSelectedItem;
    [NSFileManager.defaultManager createDirectoryAtURL:self.settings.URLByDeletingLastPathComponent
                          withIntermediateDirectories:YES attributes:nil error:NULL];
    [self.languages[self.language] writeToURL:self.settings atomically:YES encoding:NSUTF8StringEncoding error:NULL];
    [self translate];
}
- (void)reference:(id)sender { [self startReview:nil]; }
- (void)startReview:(NSURL *)file {
    NSURL *resources = NSBundle.mainBundle.resourceURL;
    NSURL *python = [resources URLByAppendingPathComponent:@"runtime/bin/python3.10"];
    NSURL *script = [resources URLByAppendingPathComponent:@"app/review_window.py"];
    setenv("PYTHONDONTWRITEBYTECODE", "1", 1);
    execl(python.fileSystemRepresentation, python.fileSystemRepresentation, "-E", "-s", "-B",
          script.fileSystemRepresentation, file ? "--open-corpus" : "--reference", file.fileSystemRepresentation, (char *)NULL);
    NSAlert *error = [[NSAlert alloc] init];
    error.messageText = [self tr:@"Could not open Chinese Review"];
    error.informativeText = [NSString stringWithUTF8String:strerror(errno)];
    [error runModal];
}

- (void)chooseCorpus:(id)sender {
    if (self.window.attachedSheet) return;
    NSOpenPanel *panel = [NSOpenPanel openPanel];
    NSMutableArray *types = [NSMutableArray array];
    for (NSString *ext in @[@"tok", @"conllu", @"doc", @"docx", @"txt"]) {
        UTType *type = [UTType typeWithFilenameExtension:ext];
        if (type) [types addObject:type];
    }
    panel.allowedContentTypes = types;
    panel.title = [self tr:@"Open Chinese corpus"];
    [panel beginSheetModalForWindow:self.window completionHandler:^(NSModalResponse result) {
        if (result == NSModalResponseOK && panel.URL) [self startReview:panel.URL];
    }];
}

- (BOOL)application:(NSApplication *)app openFile:(NSString *)filename {
    [self startReview:[NSURL fileURLWithPath:filename]];
    return NO; // exec returns only on failure
}

- (void)applicationDidFinishLaunching:(NSNotification *)notification {
    self.languages = @[@"English", @"简体中文", @"繁體中文", @"Polski", @"Português"];
    NSURL *support = [NSFileManager.defaultManager URLsForDirectory:NSApplicationSupportDirectory inDomains:NSUserDomainMask].firstObject;
    self.settings = [support URLByAppendingPathComponent:@"UDiscourse Review/language.txt"];
    NSString *pref = [NSString stringWithContentsOfURL:self.settings encoding:NSUTF8StringEncoding error:NULL];
    NSUInteger index = pref ? [self.languages indexOfObject:pref] : NSNotFound;
    self.language = index == NSNotFound ? 0 : (NSInteger)index;
    NSURL *table = [NSBundle.mainBundle.resourceURL URLByAppendingPathComponent:@"app/strings.tsv"];
    NSString *data = [NSString stringWithContentsOfURL:table encoding:NSUTF8StringEncoding error:NULL];
    NSMutableDictionary *strings = [NSMutableDictionary dictionary];
    for (NSString *line in [data componentsSeparatedByString:@"\n"]) {
        NSArray *row = [line componentsSeparatedByString:@"\t"];
        if (row.count == self.languages.count) strings[row[0]] = row;
    }
    self.strings = strings;
    NSMenu *bar = [NSMenu new];
    NSMenuItem *appItem = [bar addItemWithTitle:@"" action:NULL keyEquivalent:@""];
    NSMenu *appMenu = [[NSMenu alloc] initWithTitle:@"Chinese Review"];
    self.quitItem = [appMenu addItemWithTitle:@"Quit Chinese Review" action:@selector(terminate:) keyEquivalent:@"q"];
    appItem.submenu = appMenu;
    NSMenuItem *fileItem = [bar addItemWithTitle:@"File" action:NULL keyEquivalent:@""];
    NSMenu *fileMenu = [[NSMenu alloc] initWithTitle:@"File"];
    NSMenuItem *openItem = [fileMenu addItemWithTitle:@"Open corpus…" action:@selector(chooseCorpus:) keyEquivalent:@"o"];
    openItem.target = self;
    fileItem.submenu = fileMenu;
    self.fileItem = fileItem;
    self.openItem = openItem;
    NSApp.mainMenu = bar;

    self.window = [[NSWindow alloc] initWithContentRect:NSMakeRect(0, 0, 480, 200)
                                              styleMask:NSWindowStyleMaskTitled | NSWindowStyleMaskClosable | NSWindowStyleMaskMiniaturizable
                                                backing:NSBackingStoreBuffered defer:NO];
    self.window.title = @"Chinese Review";
    self.window.releasedWhenClosed = NO;
    NSTextField *hint = [NSTextField labelWithString:@"Open a .tok, .conllu, .doc, .docx or .txt corpus."];
    NSButton *button = [NSButton buttonWithTitle:@"Open corpus…" target:self action:@selector(chooseCorpus:)];
    button.keyEquivalent = @"\r";
    self.hint = hint;
    self.openButton = button;
    self.referenceButton = [NSButton buttonWithTitle:@"Reference" target:self action:@selector(reference:)];
    NSPopUpButton *language = [[NSPopUpButton alloc] initWithFrame:NSZeroRect pullsDown:NO];
    [language addItemsWithTitles:self.languages];
    [language selectItemAtIndex:self.language];
    language.target = self;
    language.action = @selector(changeLanguage:);
    self.languageLabel = [NSTextField labelWithString:@""];
    NSStackView *languageRow = [NSStackView stackViewWithViews:@[self.languageLabel, language]];
    languageRow.orientation = NSUserInterfaceLayoutOrientationHorizontal;
    languageRow.spacing = 6;
    [self translate];
    NSStackView *stack = [NSStackView stackViewWithViews:@[hint, button, self.referenceButton, languageRow]];
    stack.orientation = NSUserInterfaceLayoutOrientationVertical;
    stack.alignment = NSLayoutAttributeCenterX;
    stack.spacing = 14;
    stack.translatesAutoresizingMaskIntoConstraints = NO;
    NSView *content = self.window.contentView;
    [content addSubview:stack];
    [NSLayoutConstraint activateConstraints:@[
        [stack.centerXAnchor constraintEqualToAnchor:content.centerXAnchor],
        [stack.centerYAnchor constraintEqualToAnchor:content.centerYAnchor]
    ]];
    [self.window center];
    [self.window makeKeyAndOrderFront:nil];
    [NSApp activateIgnoringOtherApps:YES];
}

- (BOOL)applicationShouldTerminateAfterLastWindowClosed:(NSApplication *)app {
    return YES;
}
@end

int main(void) {
    @autoreleasepool {
        NSApplication *app = [NSApplication sharedApplication];
        [app setActivationPolicy:NSApplicationActivationPolicyRegular];
        __attribute__((objc_precise_lifetime)) CorpusLauncher *launcher = [CorpusLauncher new];
        app.delegate = launcher;
        [app run];
    }
    return 0;
}
