/* SPDX-License-Identifier: GPL-3.0-or-later */
#define UNICODE
#define _UNICODE
#include <windows.h>
#include <wchar.h>
#include <stdio.h>
int WINAPI wWinMain(HINSTANCE a,HINSTANCE b,PWSTR args,int show) {
    wchar_t root[32768], py[32768], command[32768];
    DWORD n=GetModuleFileNameW(NULL,root,32768);
    if (!n || n>=32000) return 1;
    wchar_t *end=wcsrchr(root,L'\\'); if (!end) return 1; *end=0;
    swprintf(py,32768,L"%ls\\runtime\\pythonw.exe",root);
    swprintf(command,32768,L"\"%ls\" -E -s \"%ls\\app\\voting_window.py\"",py,root);
    STARTUPINFOW startup={sizeof(STARTUPINFOW)};
    PROCESS_INFORMATION proc={0};
    if (!CreateProcessW(py,command,NULL,NULL,FALSE,0,NULL,root,&startup,&proc)) {
        MessageBoxW(NULL,L"Extract the entire ZIP into a short local folder, then open Chinese Voting.exe again.",L"Chinese Voting",MB_ICONERROR);
        return 1;
    }
    CloseHandle(proc.hThread); CloseHandle(proc.hProcess); return 0;
}
