#pragma once
#include <stdbool.h>
#include <stdint.h>
#ifdef FT_UI_DIAGNOSTICS
void ft_login_diagnose(void);
#else
bool ft_login_submit(const void *bytes,uint32_t len);
#endif
int ft_login_ui_selftest(void);
