#include <stdio.h>
#include "osdcore.h"
file_error osd_rmfile(const char *filename) { return remove(filename) ? FILERR_FAILURE : FILERR_NONE; }
int osd_is_absolute_path(const char *path) { return path[0] == '/'; }
