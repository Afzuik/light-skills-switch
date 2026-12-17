// Start only the packaged settings backend. Ignore the user's Python environment.
#include <Python.h>
#include <mach-o/dyld.h>
#include <limits.h>
#include <stdlib.h>
#include <string.h>

#define CHECK(expr) do { PyStatus s = (expr); if (PyStatus_Exception(s)) Py_ExitStatusException(s); } while (0)

static void add_path(PyConfig *config, const char *root, const char *suffix) {
    char path[PATH_MAX];
    if (snprintf(path, sizeof path, "%s/%s", root, suffix) >= sizeof path) exit(2);
    wchar_t *wide = Py_DecodeLocale(path, NULL);
    if (!wide) exit(2);
    CHECK(PyWideStringList_Append(&config->module_search_paths, wide));
    PyMem_RawFree(wide);
}

int main(void) {
    char executable[PATH_MAX], root[PATH_MAX], script[PATH_MAX];
    uint32_t size = sizeof executable;
    if (_NSGetExecutablePath(executable, &size) || !realpath(executable, root)) return 2;
    for (int i = 0; i < 2; ++i) {
        char *slash = strrchr(root, '/');
        if (!slash) return 2;
        *slash = 0;
    }
    if (snprintf(script, sizeof script, "%s/Resources/settings.py", root) >= sizeof script) return 2;
    PyPreConfig pre;
    PyPreConfig_InitIsolatedConfig(&pre);
    pre.utf8_mode = 1;
    CHECK(Py_PreInitialize(&pre));
    PyConfig config;
    PyConfig_InitIsolatedConfig(&config);
    config.site_import = 0;
    config.write_bytecode = 0;
    config.module_search_paths_set = 1;
    config.parse_argv = 0;
    CHECK(PyConfig_SetBytesString(&config, &config.home, root));
    CHECK(PyConfig_SetBytesString(&config, &config.program_name, executable));
    CHECK(PyConfig_SetBytesString(&config, &config.run_filename, script));
    add_path(&config, root, "Resources/stdlib.zip");
    add_path(&config, root, "Frameworks");
    CHECK(Py_InitializeFromConfig(&config));
    PyConfig_Clear(&config);
    return Py_RunMain();
}
