/* Forced include for the 2010 host tools (rcomp, rombuild, readimage) on a current 32-bit MinGW GCC: the headers
   GCC 3.4.5's libstdc++ pulled in by itself, and <new> ahead of e32cmn.h's own operator new declarations. */
#include <stddef.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <limits.h>
#include <malloc.h>
#include <stdarg.h>
#ifdef __cplusplus
#include <new>
#endif
typedef va_list __VALIST;
