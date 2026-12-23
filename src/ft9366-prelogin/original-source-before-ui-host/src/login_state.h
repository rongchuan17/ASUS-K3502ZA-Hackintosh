#pragma once
#include <stdbool.h>
#include <sys/types.h>
/* NULL from CopyConsoleUser is documented for both "no logged-in user" and
 * errors. Require independent console ownership and a live root loginwindow. */
bool ft_prelogin_policy(bool haveName,uid_t uid,bool namedLoginWindow,
                       bool consoleStatOK,uid_t consoleOwner,pid_t rootLoginPID);
bool ft_no_console_user(void);
pid_t ft_root_loginwindow_pid(void);
