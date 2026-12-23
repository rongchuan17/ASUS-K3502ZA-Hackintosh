#import <PDFKit/PDFKit.h>
int main(int argc,char**argv){@autoreleasepool{
 PDFDocument*d=[[PDFDocument alloc]initWithURL:[NSURL fileURLWithPath:[NSString stringWithUTF8String:argv[1]]]];
 if(!d)return 1;
 printf("pages=%lu\n%s\n",(unsigned long)d.pageCount,d.string.UTF8String);
}}
