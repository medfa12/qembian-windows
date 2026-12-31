// An `as` in front of the ARM toolchain's own, for the kernel's assembler-in-C++ files (scripts/win/symbian.py; found
// through -B). GCC 4.6 keeps the hidden pointer of a function that returns a structure in a scratch register, in naked
// functions too: `mov r3, r0` before the author's code (TDesC8::Mid(pos, len) then loses len) and `mov r0, r3` after it.
// The pair is dropped where a naked function has nothing else of the compiler's own; everything else goes through as is.
#include <windows.h>
#include <fstream>
#include <regex>
#include <string>
#include <vector>

static void filter(const std::string &path)
{
    std::ifstream in(path.c_str(), std::ios::binary);
    if (!in) return;
    std::vector<std::string> l;
    for (std::string s; std::getline(in, s);) l.push_back(s);
    in.close();
    static const std::regex open("^@ [0-9]+ \".*\" 1\r?$"), shut("^@ 0 \"\" 2\r?$");
    static const std::regex first("^\tmov\t(r[0-9]+|ip), r0\r?$"), last("^\tmov\tr0, (r[0-9]+|ip)\r?$");
    bool changed = false;
    for (size_t i = 0; i < l.size(); i++) {
        if (l[i].find("@ Naked Function:") == std::string::npos) continue;
        std::vector<size_t> own;            // the compiler's instructions in this function
        size_t asmFirst = 0, asmLast = 0, j = i + 1;
        bool app = false;
        for (; j < l.size() && l[j].find("\t.size") != 0; j++) {
            if (!app && std::regex_match(l[j], open)) { app = true; if (!asmFirst) asmFirst = j; }
            else if (app) { if (std::regex_match(l[j], shut)) { app = false; asmLast = j; } }
            else if (l[j].size() > 1 && l[j][0] == '\t' && l[j][1] != '.' && l[j][1] != '@') own.push_back(j);
        }
        std::smatch a, b;
        if (own.size() == 2 && asmFirst && own[0] < asmFirst && own[1] > asmLast &&
            std::regex_match(l[own[0]], a, first) && std::regex_match(l[own[1]], b, last) && a[1] == b[1]) {
            l[own[0]].clear(); l[own[1]].clear();
            changed = true;
        }
        i = j;
    }
    if (!changed) return;
    std::ofstream out(path.c_str(), std::ios::binary);
    for (size_t i = 0; i < l.size(); i++) out << l[i] << '\n';
}

int main(int argc, char **argv)
{
    for (int i = 1; i < argc; i++) {
        std::string s = argv[i];
        if (s.size() > 2 && s.compare(s.size() - 2, 2, ".s") == 0) filter(s);
    }
    STARTUPINFOA si = { sizeof si };
    PROCESS_INFORMATION pi;
    std::string cmd = GetCommandLineA();
    if (!CreateProcessA(REAL_AS, &cmd[0], 0, 0, TRUE, 0, 0, 0, &si, &pi)) return 1;
    WaitForSingleObject(pi.hProcess, INFINITE);
    DWORD r = 1;
    GetExitCodeProcess(pi.hProcess, &r);
    return r;
}