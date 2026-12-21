// SPDX-License-Identifier: Apache-2.0
// Standard recovery API 3. TeamWin is responsible for package signature
// verification. Check just the first known stored member in memory and
// report on the inherited status pipe. No extraction, file writes or scripts.
#include <errno.h>
#include <fcntl.h>
#include <limits.h>
#include <stdint.h>
#include <string.h>
#include <sys/stat.h>
#include <unistd.h>
#include <zlib.h>

namespace {
constexpr char name[] = "pdx256/ram.txt";
constexpr char payload[] = "PDX256 R5.35\napi=3\nmode=ram\n";
constexpr char pass[] = "ui_print PDX535 PASS\nui_print\n";
constexpr size_t n = sizeof(payload) - 1;
constexpr size_t k = sizeof(name) - 1;

int statusPipe(const char* arg) {
    if (!arg[0] || arg[0] == '0') return -1;
    int fd = 0;
    for (unsigned i = 0; arg[i]; i++) {
        int digit = arg[i] - '0';
        if (i >= 10 || digit < 0 || digit > 9 || fd > (INT_MAX - digit) / 10) return -1;
        fd = 10 * fd + digit;
    }
    struct stat st{};
    int flags = fcntl(fd, F_GETFL);
    if (fd <= 2 || flags == -1 || (flags & O_ACCMODE) != O_WRONLY ||
        fstat(fd, &st) || !S_ISFIFO(st.st_mode)) return -1;
    return fd;
}

unsigned le16(const unsigned char* s) {
    return unsigned(s[0]) | (unsigned(s[1]) << 8);
}
uint32_t le32(const unsigned char* s) {
    return uint32_t(le16(s)) | (uint32_t(le16(s+2)) << 16);
}
bool readPayload(int fd) {
    struct stat st{};
    unsigned char local[30 + k + n + 4]{};
    if (fstat(fd, &st) || !S_ISREG(st.st_mode) || st.st_size < off_t(sizeof(local)) ||
        st.st_size > (768 << 10) || pread(fd, local, sizeof(local), 0) != ssize_t(sizeof(local)))
        return false;
    const unsigned char* data = local + 30 + k;
    return le32(local) == 0x04034b50 && le16(local + 4) == 20 &&
        le16(local + 6) == 0 && le16(local + 8) == 0 &&
        le32(local + 18) == n && le32(local + 22) == n &&
        le16(local + 26) == k && le16(local + 28) == 0 &&
        memcmp(local + 30, name, k) == 0 && memcmp(data, payload, n) == 0 &&
        le32(local + 14) == crc32(0, data, n) && le32(data + n) == 0x04034b50;
}
}

int main(int argc, char** argv) {
    if (argc != 4 || strcmp(argv[1], "3") || argv[3][0] != '/') return 2;
    int pipe = statusPipe(argv[2]);
    if (pipe < 0) return 2;
    int fd = open(argv[3], O_RDONLY | O_CLOEXEC | O_NOCTTY | O_NONBLOCK);
    if (fd < 0) return 3;
    const bool ok = readPayload(fd);
    if (close(fd) || !ok) return 4;
    ssize_t result;
    do {
        result = write(pipe, pass, sizeof(pass)-1);
    } while (result < 0 && errno == EINTR);
    return result == ssize_t(sizeof(pass)-1) ? 0 : 5;
}
