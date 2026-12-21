// SPDX-License-Identifier: Apache-2.0
// API 3 test updater for PDX256 R5.33. TeamWin verifies the whole-file
// signature before launching. This reads only the known first local member,
// never executes a script and never uses package names as output paths.
#include <errno.h>
#include <fcntl.h>
#include <limits.h>
#include <stdint.h>
#include <string.h>
#include <sys/stat.h>
#include <sys/vfs.h>
#include <unistd.h>
#include <zlib.h>

namespace {
#if PDX_PACKAGE == 1
#define PDX_LABEL "first"
constexpr unsigned compression=0;
#elif PDX_PACKAGE == 2
#define PDX_LABEL "second"
constexpr unsigned compression=8;
#else
#error "Select a test package"
#endif
constexpr char zipName[]=PDX_LABEL ".zip";
constexpr char resultName[]=PDX_LABEL ".txt";
constexpr char payloadName[]="pdx256/" PDX_LABEL ".txt";
constexpr char folder[]="/mnt/pdx533";
constexpr char fullPath[]="/mnt/pdx533/" PDX_LABEL ".zip";
constexpr char expected[]="PDX256 R5.33\npackage=" PDX_LABEL ".zip\nmethod="
#if PDX_PACKAGE == 1
"stored"
#else
"deflated"
#endif
"\napi=3\n";
constexpr char started[]="ui_print PDX533 " PDX_LABEL " begin\nprogress 1.0 0\n";
constexpr char finished[]="set_progress 1.0\nui_print PDX533 " PDX_LABEL " verified\n";
constexpr size_t n=sizeof(expected)-1;
static_assert(n<128);
constexpr int readFlags=O_RDONLY|O_NONBLOCK|O_NOFOLLOW|O_CLOEXEC|O_NOCTTY;
constexpr uid_t owner=0;

int statusPipe(const char* arg) {
    if (!arg || !arg[0] || arg[0]=='0') return -1;
    int fd=0;
    for (unsigned i=0;arg[i];i++) {
        int digit=arg[i]-'0';
        if (i>=10 || digit<0 || digit>9 || fd>(INT_MAX-digit)/10) return -1;
        fd=10*fd+digit;
    }
    struct stat st{};
    int flags=fcntl(fd,F_GETFL);
    return fd>2 && flags!=-1 && (flags&O_ACCMODE)==O_WRONLY &&
        !fstat(fd,&st) && S_ISFIFO(st.st_mode) ? fd : -1;
}

bool emit(int fd,const void* buf,size_t len) {
    for (unsigned i=0;i<8;++i) {
        ssize_t done=write(fd,buf,len);
        if (done<0 && errno==EINTR) continue;
        return done==ssize_t(len);
    }
    return false;
}

unsigned le16(const unsigned char* s) {
    return unsigned(s[0]) | (unsigned(s[1])<<8);
}
uint32_t le32(const unsigned char* s) {
    return uint32_t(le16(s)) | (uint32_t(le16(s+2))<<16);
}
bool regular(int fd,dev_t dev,struct stat& info) {
    return fd>=0 && !fstat(fd,&info) && S_ISREG(info.st_mode) && info.st_nlink==1 &&
        info.st_uid==owner && (info.st_mode&07777)==0600 && info.st_dev==dev;
}

bool extract(int fd,unsigned char* payload) {
    unsigned char head[30]{},buf[256]{};
    char name[sizeof(payloadName)-1]{};
    if (pread(fd,head,sizeof(head),0)!=ssize_t(sizeof(head)) ||
        le32(head)!=0x04034b50 || le16(head+4)!=20 || le16(head+6)!=0 ||
        le16(head+8)!=compression || le32(head+22)!=n ||
        le16(head+26)!=sizeof(name) || le16(head+28)!=0) return false;
    const size_t clen=le32(head+18);
    if (!clen || clen>sizeof(buf) ||
        pread(fd,name,sizeof(name),sizeof(head))!=ssize_t(sizeof(name)) ||
        memcmp(name,payloadName,sizeof(name)) ||
        pread(fd,buf,clen,sizeof(head)+sizeof(name))!=ssize_t(clen)) return false;
    if constexpr (compression==0) {
        if (clen!=n) return false;
        memcpy(payload,buf,n);
    } else {
        z_stream z{};
        z.next_in=buf;
        z.avail_in=static_cast<uInt>(clen);
        z.next_out=payload;
        z.avail_out=n+1;
        if (inflateInit2(&z,-MAX_WBITS)!=Z_OK) return false;
        bool valid=inflate(&z,Z_FINISH)==Z_STREAM_END && z.total_in==clen && z.total_out==n;
        if (inflateEnd(&z)!=Z_OK || !valid) return false;
    }
    return crc32(0,payload,n)==le32(head+14) && !memcmp(payload,expected,n);
}

int install(int dir) {
    struct stat base{},st{},created{};
    struct statfs fs{};
    if (dir<0 || fstat(dir,&base) || !S_ISDIR(base.st_mode) || base.st_uid!=owner ||
        (base.st_mode&07777)!=0700 || fstatfs(dir,&fs) || fs.f_type!=0x01021994) return 4;
    int fd=openat(dir,zipName,readFlags);
    if (!regular(fd,base.st_dev,st) || st.st_size<=0 || st.st_size>(768<<10)) return 5;
    unsigned char payload[n+1]{},result[n+1]{};
    if (!extract(fd,payload) || close(fd)) return 6;
    int out=openat(dir,resultName,O_WRONLY|O_CREAT|O_EXCL|O_NOFOLLOW|O_CLOEXEC,0600);
    if (out<0) return 7;
    if (!regular(out,base.st_dev,created) || created.st_size || !emit(out,payload,n) ||
        fsync(out) || close(out)) return 8;
    int check=openat(dir,resultName,readFlags);
    if (!regular(check,base.st_dev,st) || st.st_ino!=created.st_ino ||
        st.st_size!=off_t(n) || pread(check,result,sizeof(result),0)!=ssize_t(n) ||
        memcmp(result,expected,n) || close(check)) return 9;
    return 0;
}
}
int main(int argc,char** argv) {
    if (argc!=4 || getuid()!=owner || geteuid()!=owner || strcmp(argv[1],"3") ||
        strcmp(argv[3],fullPath)) return 2;
    int ui=statusPipe(argv[2]);
    if (ui<0) return 2;
    if (!emit(ui,started,sizeof(started)-1)) return 3;
    umask(0077);
    int dir=open(folder,readFlags|O_DIRECTORY);
    int code=install(dir);
    if (code) return code;
    if (close(dir) || !emit(ui,finished,sizeof(finished)-1)) return 10;
    return 0;
}
