/* SPDX-License-Identifier: GPL-3.0-or-later */
#include <mach-o/dyld.h>
#include <limits.h>
#include <stdint.h>
#include <unistd.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
int main(void) {
    char path[PATH_MAX], resolved[PATH_MAX], py[PATH_MAX], script[PATH_MAX];
    uint32_t size=sizeof(path);
    if (_NSGetExecutablePath(path,&size)!=0 || !realpath(path,resolved)) return 1;
    char *end=strrchr(resolved,'/'); if(!end) return 1; *end=0;
    if(snprintf(py,sizeof(py),"%s/../Resources/runtime/bin/python3.10",resolved)>=(int)sizeof(py)) return 1;
    if(snprintf(script,sizeof(script),"%s/../Resources/app/voting_window.py",resolved)>=(int)sizeof(script)) return 1;
    execl(py,py,"-E","-s",script,(char *)NULL);
    perror("Chinese Voting"); return 1;
}
