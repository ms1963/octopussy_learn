/* Reads {"n": <integer>} from stdin, writes a JSON result to stdout. */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

int main(void) {
    char buf[4096];
    size_t len = fread(buf, 1, sizeof(buf) - 1, stdin);
    buf[len] = '\0';
    char *p = strstr(buf, "\"n\"");
    if (!p || !(p = strchr(p, ':'))) {
        printf("{\"content\": \"missing integer n\", \"isError\": true}\n");
        return 0;
    }
    char *end;
    long long n = strtoll(p + 1, &end, 10);
    if (end == p + 1 || n < 0) {
        printf("{\"content\": \"n must be a non-negative integer\", \"isError\": true}\n");
        return 0;
    }
    long long divisor = 0;
    if (n < 2) divisor = -1;
    for (long long d = 2; divisor == 0 && d <= n / d; d++)
        if (n % d == 0) divisor = d;
    if (divisor == 0)
        printf("{\"content\": \"%lld is prime\", \"isError\": false, \"data\": {\"prime\": true}}\n", n);
    else if (divisor < 0)
        printf("{\"content\": \"%lld is not prime\", \"isError\": false, \"data\": {\"prime\": false}}\n", n);
    else
        printf("{\"content\": \"%lld is not prime (divisible by %lld)\", \"isError\": false, "
               "\"data\": {\"prime\": false, \"divisor\": %lld}}\n", n, divisor, divisor);
    return 0;
}
