/* Verification gate for docs/superpowers/specs/2026-11-21-honest-timelock-design.md:
   hand-written C squaring with GMP vs the gmpy2 call the app uses.
   Build: cc -O3 -I/opt/homebrew/include bench/gmp_squaring.c -L/opt/homebrew/lib -lgmp -o /tmp/sq */
#include <gmp.h>
#include <stdio.h>
#include <time.h>
static double now(){struct timespec t;clock_gettime(CLOCK_MONOTONIC,&t);return t.tv_sec+t.tv_nsec/1e9;}
int main(){
  gmp_randstate_t r; gmp_randinit_default(r); gmp_randseed_ui(r,12345);
  mpz_t p,q,N,y,y2,e; mpz_inits(p,q,N,y,y2,e,NULL);
  mpz_urandomb(p,r,1024); mpz_setbit(p,1023); mpz_nextprime(p,p);
  mpz_urandomb(q,r,1024); mpz_setbit(q,1023); mpz_nextprime(q,q); mpz_mul(N,p,q);
  long k=2000000; double t;
  mpz_set_ui(y,3); mpz_set_ui(e,0); mpz_setbit(e,k);
  t=now(); mpz_powm(y,y,e,N); printf("mpz_powm 2^k   : %.0f sq/s\n",k/(now()-t));
  mpz_set_ui(y2,3); t=now(); for(long i=0;i<k;i++){mpz_mul(y2,y2,y2);mpz_mod(y2,y2,N);} printf("mul+mod loop   : %.0f sq/s\n",k/(now()-t));
  printf("same result: %d\n", mpz_cmp(y,y2)==0);
}
