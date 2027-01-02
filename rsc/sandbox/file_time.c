/* file_time.c - a file's time, read by a command the rerun runs, is the chat's and never the rerun's.
 *
 * libfaketime holds the clock at each call's own time, and the kernel stamps a file by the real one,
 * so a command that reads the time of a file it has just made - a zip of a folder, a long listing -
 * would read the rerun's. Preloaded into every command, this gives each time at or after
 * FILE_TIME_BEGAN, when the rerun's sandbox began by the real clock, as FILE_TIME_NOW, the call's own.
 * Every earlier time is one a command set or an earlier call left (sandbox.py's dated), and stands.
 */
#define _GNU_SOURCE
#include <dlfcn.h>
#include <limits.h>
#include <stdlib.h>
#include <sys/stat.h>

_Static_assert(sizeof(struct stat) == sizeof(struct stat64), "stat64 is stat on this ABI");

static long long began = LLONG_MAX, now;

__attribute__((constructor)) static void read_environment(void) {
    const char *from = getenv("FILE_TIME_BEGAN"), *to = getenv("FILE_TIME_NOW");
    if (from && to) {
        began = atoll(from);
        now = atoll(to);
    }
}

static void dated(struct timespec *time) {
    if (time->tv_sec >= began) {
        time->tv_sec = now;
        time->tv_nsec = 0;
    }
}

static int all_dated(int got, struct stat *of) {
    if (got == 0) {
        dated(&of->st_atim);
        dated(&of->st_mtim);
        dated(&of->st_ctim);
    }
    return got;
}

/* The function of this name that this library stands before; found at the first call, since another
 * library's constructor may ask for a file's time before this one's has run. */
#define NEXT(name) ({ static __typeof__(name) *next; if (!next) next = (__typeof__(name) *)dlsym(RTLD_NEXT, #name); next; })

int stat(const char *restrict path, struct stat *restrict of) { return all_dated(NEXT(stat)(path, of), of); }
int lstat(const char *restrict path, struct stat *restrict of) { return all_dated(NEXT(lstat)(path, of), of); }
int fstat(int file, struct stat *of) { return all_dated(NEXT(fstat)(file, of), of); }
int fstatat(int folder, const char *restrict path, struct stat *restrict of, int flags) {
    return all_dated(NEXT(fstatat)(folder, path, of, flags), of);
}

int stat64(const char *restrict path, struct stat64 *restrict of) { return stat(path, (struct stat *)of); }
int lstat64(const char *restrict path, struct stat64 *restrict of) { return lstat(path, (struct stat *)of); }
int fstat64(int file, struct stat64 *of) { return fstat(file, (struct stat *)of); }
int fstatat64(int folder, const char *restrict path, struct stat64 *restrict of, int flags) {
    return fstatat(folder, path, (struct stat *)of, flags);
}

static void dated_x(struct statx_timestamp *time) {
    if (time->tv_sec >= began) {
        time->tv_sec = now;
        time->tv_nsec = 0;
    }
}

int statx(int folder, const char *restrict path, int flags, unsigned int mask, struct statx *restrict of) {
    int got = NEXT(statx)(folder, path, flags, mask, of);
    if (got == 0) {
        dated_x(&of->stx_atime);
        dated_x(&of->stx_btime);
        dated_x(&of->stx_mtime);
        dated_x(&of->stx_ctime);
    }
    return got;
}
