#include "nce_lzhf_v13.h"
#include <limits.h>
#include <stdbool.h>
#include <stdlib.h>
#include <string.h>

#define LIT_SYMBOLS 513u
#define DIST_SYMBOLS 16u
#define END_SYMBOL 512u
#define MAX_BITS 24u
#ifndef NCE_HASH_BITS
#define NCE_HASH_BITS 20u
#endif
#ifndef NCE_CHAIN_DEPTH
#define NCE_CHAIN_DEPTH 128u
#endif
#ifndef NCE_LAZY_PARSE
#define NCE_LAZY_PARSE 1
#endif
#define HASH_BITS NCE_HASH_BITS
#define HASH_SIZE (1u << HASH_BITS)
#define HUFF_HEADER (4u + LIT_SYMBOLS + DIST_SYMBOLS)

typedef struct { uint64_t freq, serial; int left, right, symbol; } hnode_t;
typedef struct { uint32_t code; uint8_t length; } hcode_t;
typedef struct { uint8_t *p; size_t n, cap; uint64_t acc; unsigned bits; } bitwriter_t;
typedef struct { const uint8_t *p; size_t n, bitpos; } bitreader_t;

static int reserve(uint8_t **p,size_t *cap,size_t need){
    if (need <= *cap) return 0;
    size_t nc = *cap ? *cap : 1024;
    while (nc < need) { if (nc > SIZE_MAX / 2) return -1; nc *= 2; }
    uint8_t *q = realloc(*p, nc);
    if (!q) return -1;
    *p = q; *cap = nc; return 0;
}
static int bit_put(bitwriter_t*w,uint32_t value,unsigned bits){
    if (bits > 31) return -1;
    w->acc = (w->acc << bits) | (uint64_t)value;
    w->bits += bits;
    while(w->bits>=8){w->bits-=8;if(reserve(&w->p,&w->cap,w->n+1))return -1;w->p[w->n++]=(uint8_t)(w->acc>>w->bits);if(w->bits)w->acc&=((UINT64_C(1)<<w->bits)-1);else w->acc=0;}
    return 0;
}
static int bit_finish(bitwriter_t*w){if(w->bits){if(reserve(&w->p,&w->cap,w->n+1))return -1;w->p[w->n++]=(uint8_t)(w->acc<<(8-w->bits));w->acc=0;w->bits=0;}return 0;}
static int bit_get(bitreader_t*r,unsigned *out){if(r->bitpos>=r->n*8u)return -1;size_t pos=r->bitpos++;*out=(r->p[pos/8u]>>(7u-(unsigned)(pos%8u)))&1u;return 0;}

static bool node_less(const hnode_t*n,int a,int b){return n[a].freq<n[b].freq||(n[a].freq==n[b].freq&&n[a].serial<n[b].serial);}
static void heap_push(int*h,size_t*n,const hnode_t*nodes,int value){size_t i=(*n)++;h[i]=value;while(i){size_t p=(i-1)/2;if(!node_less(nodes,h[i],h[p]))break;int t=h[i];h[i]=h[p];h[p]=t;i=p;}}
static int heap_pop(int*h,size_t*n,const hnode_t*nodes){int root=h[0],last=h[--(*n)];if(*n){h[0]=last;size_t i=0;for(;;){size_t l=i*2+1,r=l+1,b=i;if(l<*n&&node_less(nodes,h[l],h[b]))b=l;if(r<*n&&node_less(nodes,h[r],h[b]))b=r;if(b==i)break;int t=h[i];h[i]=h[b];h[b]=t;i=b;}}return root;}
typedef struct {uint32_t symbol;uint64_t freq;} freq_item_t;
static int cmp_freq_item(const void*a,const void*b){const freq_item_t*x=a,*y=b;if(x->freq<y->freq)return -1;if(x->freq>y->freq)return 1;return x->symbol<y->symbol?-1:x->symbol>y->symbol?1:0;}
static int make_lengths(const uint64_t*freq,uint32_t count,uint8_t*lengths){
    memset(lengths,0,count);size_t leaves=0;for(uint32_t i=0;i<count;i++)if(freq[i])leaves++;
    if (!leaves) return 0;
    if (leaves == 1) { for (uint32_t i=0;i<count;i++) if (freq[i]) { lengths[i]=1; return 0; } }
    size_t maxnodes=2*leaves-1;hnode_t*nodes=calloc(maxnodes,sizeof(hnode_t));int*heap=calloc(maxnodes,sizeof(int));if(!nodes||!heap){free(nodes);free(heap);return -1;}
    size_t hn=0,nn=0;uint64_t serial=0;
    for(uint32_t s=0;s<count;s++)if(freq[s]){nodes[nn]=(hnode_t){freq[s],serial++,-1,-1,(int)s};heap_push(heap,&hn,nodes,(int)nn);nn++;}
    while(hn>1){int a=heap_pop(heap,&hn,nodes),b=heap_pop(heap,&hn,nodes);nodes[nn]=(hnode_t){nodes[a].freq+nodes[b].freq,serial++,a,b,-1};heap_push(heap,&hn,nodes,(int)nn);nn++;}
    typedef struct{int node;uint32_t depth;} frame_t;frame_t*stack=calloc(nn+1,sizeof(frame_t));if(!stack){free(nodes);free(heap);return -1;}size_t sp=0;stack[sp++]=(frame_t){heap[0],0};uint32_t maxlen=0;
    while(sp){frame_t f=stack[--sp];hnode_t*n=&nodes[f.node];if(n->symbol>=0){uint32_t d=f.depth?f.depth:1;if(d>255){free(stack);free(nodes);free(heap);return -1;}lengths[n->symbol]=(uint8_t)d;if(d>maxlen)maxlen=d;}else{stack[sp++]=(frame_t){n->left,f.depth+1};stack[sp++]=(frame_t){n->right,f.depth+1};}}
    free(stack);free(nodes);free(heap);
    if(maxlen<=MAX_BITS)return 0;
    uint32_t*counts=calloc(maxlen+1,sizeof(uint32_t));freq_item_t*items=calloc(leaves,sizeof(freq_item_t));if(!counts||!items){free(counts);free(items);return -1;}
    uint32_t overflow=0,k=0;for(uint32_t s=0;s<count;s++)if(lengths[s]){uint32_t d=lengths[s];if(d>MAX_BITS){d=MAX_BITS;overflow++;}counts[d]++;items[k++]=(freq_item_t){s,freq[s]};}
    while(overflow>0){int bits=(int)MAX_BITS-1;while(bits>0&&counts[bits]==0)bits--;if(bits==0){free(counts);free(items);return -1;}counts[bits]--;counts[bits+1]+=2;counts[MAX_BITS]--;overflow-=2;}
    qsort(items,leaves,sizeof(freq_item_t),cmp_freq_item);memset(lengths,0,count);k=0;
    for(int bits=(int)MAX_BITS;bits>=1;bits--)for(uint32_t j=0;j<counts[bits];j++){if(k>=leaves){free(counts);free(items);return -1;}lengths[items[k++].symbol]=(uint8_t)bits;}
    free(counts);free(items);return k==leaves?0:-1;
}
static int make_codes(const uint8_t*lengths,uint32_t count,hcode_t*codes,uint8_t*max_out){
    uint32_t counts[MAX_BITS+1]={0},next[MAX_BITS+1]={0};uint32_t max=0;
    memset(codes,0,count*sizeof(hcode_t));for(uint32_t i=0;i<count;i++){if(lengths[i]>MAX_BITS)return -1;if(lengths[i]){counts[lengths[i]]++;if(lengths[i]>max)max=lengths[i];}}
    uint32_t code=0;for(uint32_t bits=1;bits<=max;bits++){if(bits==1)code=0;else code=(code+counts[bits-1])<<1;if((uint64_t)code+counts[bits]>(UINT64_C(1)<<bits))return -1;next[bits]=code;}
    for(uint32_t s=0;s<count;s++){uint32_t len=lengths[s];if(len){codes[s].code=next[len]++;codes[s].length=(uint8_t)len;}}
    *max_out=(uint8_t)max;return 0;
}
static size_t choose_hash_size(size_t n) {
    /* Keep roughly two hash buckets per input byte, capped by HASH_BITS. */
    size_t wanted = n >= (size_t)HASH_SIZE / 2u ? (size_t)HASH_SIZE : n * 2u;
    if (wanted < 2u) wanted = 2u;
    size_t size = 1u;
    while (size < wanted && size < (size_t)HASH_SIZE) size <<= 1u;
    return size;
}
static uint32_t hash3(const uint8_t *p, unsigned bits) {
    uint32_t k = ((uint32_t)p[0] << 16) | ((uint32_t)p[1] << 8) | p[2];
    return (k * 2654435761u) >> (32u - bits);
}

int nce_lzhf_compress_v13(const uint8_t*input,size_t n,uint8_t**output,size_t*output_size){
    if ((!input && n) || !output || !output_size) return -1;
    *output = NULL; *output_size = 0;
    if(n>UINT32_MAX)return -2;
    size_t hash_size = choose_hash_size(n);
    unsigned hash_bits = 0;
    for (size_t value = hash_size; value > 1u; value >>= 1u) hash_bits++;
    if (hash_bits == 0) hash_bits = 1;
    uint16_t *symbols = malloc((n + 1u) * sizeof(uint16_t));
    /* Accepted match offsets are capped at 65,535 by the search loop. */
    uint16_t *distances = calloc(n + 1u, sizeof(uint16_t));
    int32_t *prev = malloc((n ? n : 1u) * sizeof(int32_t));
    int32_t *head = malloc(hash_size * sizeof(int32_t));
    if(!symbols||!distances||!prev||!head){free(symbols);free(distances);free(prev);free(head);return -3;}
    for (size_t i = 0; i < hash_size; i++) head[i] = -1;
    for (size_t i=0;i<n;i++) prev[i] = -1;
    uint64_t lit_freq[LIT_SYMBOLS]={0},dist_freq[DIST_SYMBOLS]={0};size_t pos=0,nt=0;
    while(pos<n){uint32_t best_len=0,best_off=0;
        if(pos+3<n){uint32_t h=hash3(input+pos,hash_bits);int32_t p=head[h];unsigned searched=0;size_t maxlen=n-pos;if(maxlen>258)maxlen=258;
            while(p>=0&&searched<NCE_CHAIN_DEPTH){uint32_t off=(uint32_t)(pos-(size_t)p);
                if(input[p]==input[pos]&&input[p+1]==input[pos+1]&&input[p+2]==input[pos+2]){searched++;if(off>65535)break;uint32_t ln=3;while(ln<maxlen&&input[pos+ln]==input[pos+ln-off])ln++;if(ln>best_len){best_len=ln;best_off=off;if(ln==maxlen)break;}}
                p=prev[p];
            }
        }
#if NCE_LAZY_PARSE
        /* Lazy parsing: emit one literal when the next position has a materially longer match. */
        if (best_len >= 4 && pos + 4 < n) {
            uint32_t h2 = hash3(input + pos + 1, hash_bits);
            int32_t p2 = head[h2];
            unsigned searched2 = 0;
            uint32_t next_len = 0;
            size_t next_max = n - (pos + 1);
            if (next_max > 258) next_max = 258;
            while (p2 >= 0 && searched2 < NCE_CHAIN_DEPTH) {
                uint32_t off2 = (uint32_t)((pos + 1) - (size_t)p2);
                if (input[p2] == input[pos + 1] && input[p2 + 1] == input[pos + 2] && input[p2 + 2] == input[pos + 3]) {
                    searched2++;
                    if (off2 > 65535u) break;
                    uint32_t ln2 = 3;
                    while (ln2 < next_max && input[pos + 1 + ln2] == input[pos + 1 + ln2 - off2]) ln2++;
                    if (ln2 > next_len) { next_len = ln2; if (ln2 == next_max) break; }
                }
                p2 = prev[p2];
            }
            if (next_len > best_len + 1u) {
                symbols[nt] = input[pos]; distances[nt] = 0; nt++; lit_freq[input[pos]]++;
                if (pos + 2 < n) { uint32_t h0 = hash3(input + pos, hash_bits); prev[pos] = head[h0]; head[h0] = (int32_t)pos; }
                pos++;
                continue;
            }
        }
#endif
        if(best_len>=4){uint16_t sym=(uint16_t)(256u+best_len-3u);symbols[nt]=sym;distances[nt]=best_off;nt++;lit_freq[sym]++;uint32_t cat=0;while((1u<<(cat+1u))<=best_off&&cat<15u)cat++;dist_freq[cat]++;
            size_t end=pos+best_len,j=pos,stop=end<n-2?end:n-2;while(j<stop){uint32_t h=hash3(input+j,hash_bits);prev[j]=head[h];head[h]=(int32_t)j;j++;}pos=end;
        }else{symbols[nt]=(uint16_t)input[pos];distances[nt]=0;nt++;lit_freq[input[pos]]++;if(pos+2<n){uint32_t h=hash3(input+pos,hash_bits);prev[pos]=head[h];head[h]=(int32_t)pos;}pos++;}
    }
    symbols[nt]=(uint16_t)END_SYMBOL;distances[nt]=0;nt++;lit_freq[END_SYMBOL]++;
    uint8_t ll[LIT_SYMBOLS],dl[DIST_SYMBOLS],llmax=0,dlmax=0;hcode_t lc[LIT_SYMBOLS],dc[DIST_SYMBOLS];
    if(make_lengths(lit_freq,LIT_SYMBOLS,ll)||make_lengths(dist_freq,DIST_SYMBOLS,dl)||make_codes(ll,LIT_SYMBOLS,lc,&llmax)||make_codes(dl,DIST_SYMBOLS,dc,&dlmax)){free(symbols);free(distances);free(prev);free(head);return -4;}
    bitwriter_t bw={0};
    for(size_t i=0;i<nt;i++){uint32_t s=symbols[i];if(!lc[s].length||bit_put(&bw,lc[s].code,lc[s].length)){free(bw.p);free(symbols);free(distances);free(prev);free(head);return -5;}
        if(distances[i]){uint32_t d=distances[i],cat=0;while((1u<<(cat+1u))<=d&&cat<15u)cat++;if(!dc[cat].length||bit_put(&bw,dc[cat].code,dc[cat].length)||bit_put(&bw,d-(1u<<cat),cat)){free(bw.p);free(symbols);free(distances);free(prev);free(head);return -5;}}
    }
    if(bit_finish(&bw)){free(bw.p);free(symbols);free(distances);free(prev);free(head);return -5;}
    size_t total=HUFF_HEADER+bw.n;uint8_t*out=malloc(total?total:1);if(!out){free(bw.p);free(symbols);free(distances);free(prev);free(head);return -3;}
    memcpy(out,"NHL1",4);memcpy(out+4,ll,LIT_SYMBOLS);memcpy(out+4+LIT_SYMBOLS,dl,DIST_SYMBOLS);if(bw.n)memcpy(out+HUFF_HEADER,bw.p,bw.n);
    free(bw.p);free(symbols);free(distances);free(prev);free(head);*output=out;*output_size=total;return 0;
}

static int decode_symbol(bitreader_t *r, const uint8_t *lengths, uint32_t count,
                         uint8_t maxlen, uint32_t *out) {
    uint32_t counts[MAX_BITS + 1] = {0};
    uint32_t first[MAX_BITS + 1] = {0};
    uint32_t code = 0;
    for (uint32_t s = 0; s < count; ++s) if (lengths[s]) counts[lengths[s]]++;
    for (uint32_t bits = 1; bits <= maxlen; ++bits) {
        if (bits == 1) code = 0;
        else code = (code + counts[bits - 1]) << 1;
        first[bits] = code;
    }
    code = 0;
    for (uint32_t bits = 1; bits <= maxlen; ++bits) {
        unsigned bit;
        if (bit_get(r, &bit)) return -1;
        code = (code << 1) | bit;
        uint32_t c = counts[bits];
        if (c && code >= first[bits] && code - first[bits] < c) {
            uint32_t target = code - first[bits];
            for (uint32_t s = 0; s < count; ++s) {
                if (lengths[s] == bits) {
                    if (target == 0) { *out = s; return 0; }
                    target--;
                }
            }
            return -1;
        }
    }
    return -1;
}

int nce_lzhf_decompress_v13(const uint8_t*input,size_t n,size_t expected,uint8_t**output,size_t*outsize){
    if (!input || !output || !outsize || n < HUFF_HEADER || memcmp(input, "NHL1", 4) != 0) return -1;
    *output = NULL; *outsize = 0;
    const uint8_t*ll=input+4,*dl=input+4+LIT_SYMBOLS;uint8_t llmax=0,dlmax=0;hcode_t tmp[LIT_SYMBOLS];
    for(uint32_t i=0;i<LIT_SYMBOLS;i++){if(ll[i]>MAX_BITS)return -1;if(ll[i]>llmax)llmax=ll[i];}
    for(uint32_t i=0;i<DIST_SYMBOLS;i++){if(dl[i]>MAX_BITS)return -1;if(dl[i]>dlmax)dlmax=dl[i];}
    if (!ll[END_SYMBOL] || make_codes(ll,LIT_SYMBOLS,tmp,&llmax)) return -1;
    hcode_t dtmp[DIST_SYMBOLS];
    if (make_codes(dl,DIST_SYMBOLS,dtmp,&dlmax)) return -1;
    uint8_t*out=malloc(expected?expected:1);if(!out)return -3;bitreader_t br={input+HUFF_HEADER,n-HUFF_HEADER,0};size_t op=0;
    for(;;){uint32_t sym;if(decode_symbol(&br,ll,LIT_SYMBOLS,llmax,&sym)){free(out);return -21;}if(sym==END_SYMBOL)break;
        if(sym<256){if(op>=expected){free(out);return -22;}out[op++]=(uint8_t)sym;continue;}
        if(sym<257||sym>511){free(out);return -23;}uint32_t len=sym-256u+3u,cat;if(decode_symbol(&br,dl,DIST_SYMBOLS,dlmax,&cat)||cat>15u){free(out);return -24;}uint32_t extra=0;for(uint32_t b=0;b<cat;b++){unsigned bit;if(bit_get(&br,&bit)){free(out);return -25;}extra=(extra<<1)|bit;}uint32_t dist=(1u<<cat)+extra;if(!dist||dist>op||op+len>expected){free(out);return -26;}for(uint32_t j=0;j<len;j++){out[op]=out[op-dist];op++;}
    }
    if(op!=expected){free(out);return -27;}size_t rem=br.n*8u-br.bitpos;if(rem>=8u){free(out);return -28;}while(br.bitpos<br.n*8u){unsigned bit;if(bit_get(&br,&bit)||bit){free(out);return -29;}}
    *output=out;*outsize=op;return 0;
}
void nce_lzhf_free_v13(void*p){free(p);}
