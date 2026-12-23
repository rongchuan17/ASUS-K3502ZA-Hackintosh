#pragma once
#import <Foundation/Foundation.h>
#import <SystemConfiguration/SystemConfiguration.h>
#include <stdint.h>
#include <stdbool.h>
#include <sys/types.h>

#define FT_BASE "/Library/Application Support/ASUSFingerprintLogin"
#define FT_APP_BIN FT_BASE "/ASUS指纹登录.app/Contents/MacOS/ASUS指纹登录"
#define FT_SOCKET "/var/run/org.local.asus.ft9366-prelogin.sock"
#define FT_SERVICE "org.local.asus.ft9366-prelogin.v2"
#define FT_MAX_SECRET 1024
enum { FT_STATUS=1, FT_STORE=2, FT_VERIFY=3 };
enum { FT_OK=0, FT_RETRY=1, FT_ERROR=2, FT_DENIED=3 };
bool ft_transfer(int fd, void *p, size_t n, bool sendData);
bool ft_send(int fd, uint8_t kind, const void *p, uint32_t n);
bool ft_receive(int fd, uint8_t *kind, void *p, uint32_t *n, uint32_t cap);
int ft_connect(void);
bool ft_at_loginwindow(void);
uid_t ft_console_uid(void);
NSDictionary *ft_config(void);
void ft_wipe(void *p, size_t n);
