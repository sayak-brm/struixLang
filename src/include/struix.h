#ifndef _STRUIX_H
#define _STRUIX_H

/*
 * Lets a C file call struixLang words. Each file that calls words has to include
 * this header, directly or through its own headers.
 *
 * These are the words with fixed types. Other words, such as INPUT, can be called
 * without a prototype. Prototypes for words of your own go in your program. A
 * function or variable of the program takes precedence over a word.
 */

void PRINT();
void PSTACK(void);
void EXIT(void);
void RAISE(const char *message, const char *error);

double SIN(double x);
double COS(double x);
double TAN(double x);
double LOG(double x);
double EXP(double x);

int SHL(int x, int count);
int SHR(int x, int count);
int BITAND(int a, int b);
int BITOR(int a, int b);
int BITXOR(int a, int b);

int STRLEN(const char *s);
char *STRCAT(const char *a, const char *b);
char *SUBSTR(const char *s, int start, int end);

double RANDOM(void);
int RANDINT(int low, int high);

double CURRENT_TIME(void);
char *FORMAT_TIME(double time, const char *format);
void SLEEP(double seconds);

#endif
