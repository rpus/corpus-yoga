/* sorted_listing.c - every folder a command lists through readdir is listed in the order of its
 * entries' names, whatever order the filesystem keeps them in.
 *
 * A filesystem lists a folder in an order of its own: overlayfs over ext4 by a hash seeded per
 * disk, so each room's container lists the same folder in another order, and a command that writes
 * what it lists in that order - a zip of a folder, as the docx skill's pack.py makes - writes other
 * bytes in each room. Preloaded into every command the rerun runs, this reads a folder whole at its
 * first readdir, sorts the entries by name, and hands them out in that order.
 *
 * glibc alone has readdir64 and d_off; each is used where its header declares it, and on 64-bit
 * glibc readdir64 shares the entries, struct dirent64 being struct dirent.
 */
#define _GNU_SOURCE
#include <dirent.h>
#include <dlfcn.h>
#include <errno.h>
#include <pthread.h>
#include <stdlib.h>
#include <string.h>

#ifdef __GLIBC__
_Static_assert(sizeof(struct dirent) == sizeof(struct dirent64), "dirent64 is dirent on this ABI");
#endif

struct listing {
    DIR *dir;
    struct dirent **entries;
    size_t count;
    size_t next;
    struct listing *link;
};

static struct listing *listings;
static pthread_mutex_t lock = PTHREAD_MUTEX_INITIALIZER;
static struct dirent *(*real_readdir)(DIR *);
static int (*real_closedir)(DIR *);
static void (*real_rewinddir)(DIR *);
static void (*real_seekdir)(DIR *, long);

__attribute__((constructor)) static void resolve(void) {
    real_readdir = (struct dirent *(*)(DIR *))dlsym(RTLD_NEXT, "readdir");
    real_closedir = (int (*)(DIR *))dlsym(RTLD_NEXT, "closedir");
    real_rewinddir = (void (*)(DIR *))dlsym(RTLD_NEXT, "rewinddir");
    real_seekdir = (void (*)(DIR *, long))dlsym(RTLD_NEXT, "seekdir");
}

static int by_name(const void *left, const void *right) {
    return strcmp((*(struct dirent *const *)left)->d_name, (*(struct dirent *const *)right)->d_name);
}

/* The listing of `dir`, unlinked from the list where `take` is set; NULL where it has none. The
 * caller holds the lock. */
static struct listing *found(DIR *dir, int take) {
    for (struct listing **at = &listings; *at; at = &(*at)->link) {
        if ((*at)->dir == dir) {
            struct listing *hit = *at;
            if (take)
                *at = hit->link;
            return hit;
        }
    }
    return NULL;
}

static void dropped(struct listing *listing) {
    if (!listing)
        return;
    for (size_t i = 0; i < listing->count; i++)
        free(listing->entries[i]);
    free(listing->entries);
    free(listing);
}

/* The folder read whole and sorted; NULL where memory runs out, and then the folder is listed as
 * the filesystem keeps it. An entry is copied field by field: the one readdir hands out may be
 * shorter than struct dirent. */
static struct listing *read_whole(DIR *dir) {
    struct listing *listing = calloc(1, sizeof *listing);
    if (!listing)
        return NULL;
    listing->dir = dir;
    size_t room = 0;
    struct dirent *entry;
    while ((entry = real_readdir(dir)) != NULL) {
        if (listing->count == room) {
            room = room ? room * 2 : 64;
            struct dirent **grown = realloc(listing->entries, room * sizeof *grown);
            if (!grown) {
                dropped(listing);
                return NULL;
            }
            listing->entries = grown;
        }
        struct dirent *copy = calloc(1, sizeof *copy);
        if (!copy) {
            dropped(listing);
            return NULL;
        }
        copy->d_ino = entry->d_ino;
#ifdef _DIRENT_HAVE_D_OFF
        copy->d_off = entry->d_off;
#endif
        copy->d_reclen = sizeof *copy;
        copy->d_type = entry->d_type;
        strncpy(copy->d_name, entry->d_name, sizeof copy->d_name - 1);
        listing->entries[listing->count++] = copy;
    }
    qsort(listing->entries, listing->count, sizeof *listing->entries, by_name);
    return listing;
}

struct dirent *readdir(DIR *dir) {
    int kept = errno;
    pthread_mutex_lock(&lock);
    struct listing *listing = found(dir, 0);
    if (!listing) {
        listing = read_whole(dir);
        if (!listing) {
            pthread_mutex_unlock(&lock);
            errno = kept;
            return real_readdir(dir);
        }
        listing->link = listings;
        listings = listing;
    }
    struct dirent *entry = listing->next < listing->count ? listing->entries[listing->next++] : NULL;
    pthread_mutex_unlock(&lock);
    errno = kept;
    return entry;
}

#ifdef __GLIBC__
struct dirent64 *readdir64(DIR *dir) {
    return (struct dirent64 *)readdir(dir);
}
#endif

int closedir(DIR *dir) {
    pthread_mutex_lock(&lock);
    dropped(found(dir, 1));
    pthread_mutex_unlock(&lock);
    return real_closedir(dir);
}

void rewinddir(DIR *dir) {
    pthread_mutex_lock(&lock);
    dropped(found(dir, 1));
    pthread_mutex_unlock(&lock);
    real_rewinddir(dir);
}

void seekdir(DIR *dir, long position) {
    pthread_mutex_lock(&lock);
    dropped(found(dir, 1));
    pthread_mutex_unlock(&lock);
    real_seekdir(dir, position);
}
