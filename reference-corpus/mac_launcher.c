#include <limits.h>
#include <mach-o/dyld.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>

int main(void) {
    char executable[PATH_MAX], location[PATH_MAX];
    uint32_t size = sizeof(executable);
    if (_NSGetExecutablePath(executable, &size) != 0 || !realpath(executable, location)) {
        perror("Locate Chinese Review");
        return 1;
    }
    char *slash = strrchr(location, '/');
    if (!slash) return 1;
    *slash = '\0';
    char python[PATH_MAX], script[PATH_MAX];
    if (snprintf(python, sizeof(python), "%s/../Resources/runtime/bin/python3.10", location) >= (int)sizeof(python) ||
        snprintf(script, sizeof(script), "%s/../Resources/app/review_window.py", location) >= (int)sizeof(script)) {
        fputs("Chinese Review installation path is too long.\n", stderr);
        return 1;
    }
    // Prevent Python startup and child interpreters from writing into the signed bundle.
    setenv("PYTHONDONTWRITEBYTECODE", "1", 1);
    execl(python, python, "-E", "-s", "-B", script, (char *)NULL);
    perror("Start Chinese Review");
    return 1;
}
