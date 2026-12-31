/*
 * The Windows build's stand-in for ui/avrec.c: the recorder hands ffmpeg inherited pipes (posix_spawn, dup2 to
 * fds 3 and 4), which has no counterpart here. The GTK menu entry says so.
 *
 * SPDX-License-Identifier: GPL-2.0-or-later
 */
#include "qemu/osdep.h"
#include "qemu/error-report.h"

void avrec_toggle(void);
void avrec_toggle(void)
{
    warn_report("avrec: recording is not available on Windows");
}
