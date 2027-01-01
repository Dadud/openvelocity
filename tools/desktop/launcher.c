/* OpenVelocity.exe: starts the program in the folder "app" beside it, with the Python that is in there. Nothing else is used or looked up. */
#include <windows.h>

typedef int (*py_main)(int, wchar_t **);

static int stop(const wchar_t *what)
{
    MessageBoxW(NULL, what, L"OpenVelocity", MB_OK | MB_ICONWARNING);
    return 1;
}

int WINAPI wWinMain(HINSTANCE self, HINSTANCE before, PWSTR line, int show)
{
    static wchar_t folder[32768], library[32768];
    static wchar_t *args[64];
    DWORD length = GetModuleFileNameW(NULL, folder, 32000);
    HMODULE python;
    py_main run;
    int count = 0, i;

    (void)self; (void)before; (void)line; (void)show;
    SetDllDirectoryW(L""); /* not from the working folder */
    while (length && folder[length - 1] != L'\\')
        length--;
    folder[length] = 0;
    lstrcpyW(library, folder);
    lstrcatW(library, L"app\\python313.dll");
    if (GetFileAttributesW(library) == INVALID_FILE_ATTRIBUTES)
        return stop(L"The folder \"app\" is missing. Unpack the whole zip file first, then start OpenVelocity.exe from the unpacked folder.");
    python = LoadLibraryExW(library, NULL, LOAD_WITH_ALTERED_SEARCH_PATH);
    run = python ? (py_main)(void *)GetProcAddress(python, "Py_Main") : NULL;
    if (!run)
        return stop(L"A file in the folder \"app\" can't be loaded. Unpack the zip file again.");
    args[count++] = __wargv[0];
    args[count++] = L"-m";
    args[count++] = L"openvelocity.desktop";
    for (i = 1; i < __argc && count < 63; i++)
        args[count++] = __wargv[i];
    return run(count, args);
}
