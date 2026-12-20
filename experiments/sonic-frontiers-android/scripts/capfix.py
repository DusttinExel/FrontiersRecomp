import sys
p=sys.argv[1]; s=open(p).read()
def rep(a,b,n=1):
    global s
    assert s.count(a)==n,(a,s.count(a)); s=s.replace(a,b)
rep('uint8_t *ctl; } pend_t;','uint8_t *ctl; uint8_t *code; } pend_t;')
rep('free(p->ctl); *p = (pend_t){key, data, nctl, ncode, c};','uint8_t *cc = malloc(ncode); if (cc) memcpy(cc, (const void *)(uintptr_t)data, ncode); if (!cc) { pthread_mutex_unlock(&g_pend_mu); free(c); return; } free(p->ctl); free(p->code); *p = (pend_t){key, data, nctl, ncode, c, cc};')
rep('p = g_pend[i]; p.ctl = malloc(p.nctl);','p = g_pend[i]; p.code = malloc(p.ncode); if (p.code) memcpy(p.code, g_pend[i].code, p.ncode); else break; p.ctl = malloc(p.nctl);')
rep('(const void *)(uintptr_t)p.data','p.code',2)
open(p,'w').write(s); print('ok')
