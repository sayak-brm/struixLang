#ifndef _STDIO_H
#define _STDIO_H

#include "stddef.h"

#define EOF (-1)

int printf(const char *format, ...);
int scanf(const char *format, ...);
int putchar(int c);
int puts(const char *s);
int getchar(void);

#endif
