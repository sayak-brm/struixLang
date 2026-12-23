#ifndef _STDLIB_H
#define _STDLIB_H

#include "stddef.h"

#define EXIT_SUCCESS 0
#define EXIT_FAILURE 1
#define RAND_MAX 2147483647

void *malloc(size_t size);
void *calloc(size_t count, size_t size);
void free(void *ptr);

int abs(int x);
int rand(void);
void srand(unsigned int seed);
void exit(int status);

#endif
