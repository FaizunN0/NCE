#include "nce_worddict_v13.h"
#include <limits.h>
#include <stdlib.h>
#include <string.h>

typedef struct {
    uint32_t hash;
    uint32_t offset;
    uint32_t length;
    uint32_t frequency;
    int32_t next;
} word_record_t;
typedef struct { uint64_t net; uint32_t index; } selected_t;
static int is_word_byte(uint8_t c) {
    return (c >= 'A' && c <= 'Z') || (c >= 'a' && c <= 'z') ||
           (c >= '0' && c <= '9') || c == '_' || c >= 0x80;
}
static uint32_t word_hash(const uint8_t *p, size_t n) {
    uint32_t h = 2166136261u;
    for (size_t i=0; i<n; ++i) { h ^= p[i]; h *= 16777619u; }
    return h;
}
static int better_selected(const uint8_t *input, const word_record_t *records,
                           uint64_t net_a, uint32_t ia,
                           uint64_t net_b, uint32_t ib) {
    if (net_a != net_b) return net_a > net_b;
    if (records[ia].frequency != records[ib].frequency)
        return records[ia].frequency > records[ib].frequency;
    size_t n = records[ia].length < records[ib].length ? records[ia].length : records[ib].length;
    int c = memcmp(input + records[ia].offset, input + records[ib].offset, n);
    if (c) return c < 0;
    return records[ia].length < records[ib].length;
}
static int add_size(size_t *a, size_t b) {
    if (SIZE_MAX - *a < b) return -1;
    *a += b; return 0;
}
int nce_worddict_prepare_v13(const uint8_t *input, size_t n,
                             uint8_t **prefix, size_t *prefix_n,
                             uint8_t **transformed, size_t *transformed_n) {
    if ((!input && n) || !prefix || !prefix_n || !transformed || !transformed_n) return -1;
    *prefix=NULL; *prefix_n=0; *transformed=NULL; *transformed_n=0;
    if (n < 64 || n > UINT32_MAX) return 1;
    if (memchr(input, 0xFF, n) != NULL) return 1;
    size_t bucket_count=1024, target=n/8;
    while (bucket_count < target && bucket_count < (1u<<20)) bucket_count <<= 1;
    int32_t *heads=(int32_t*)malloc(bucket_count*sizeof(int32_t));
    if (!heads) return -2;
    for(size_t i=0;i<bucket_count;i++) heads[i]=-1;
    size_t cap=1024, count=0;
    word_record_t *records=(word_record_t*)malloc(cap*sizeof(word_record_t));
    if(!records){free(heads);return -2;}
    size_t i=0;
    while(i<n) {
        if(!is_word_byte(input[i])) { i++; continue; }
        size_t start=i; while(i<n && is_word_byte(input[i])) i++;
        size_t len=i-start;
        if(len<4 || len>UINT32_MAX) continue;
        uint32_t h=word_hash(input+start,len); size_t b=(size_t)h&(bucket_count-1);
        int32_t found=-1;
        for(int32_t r=heads[b];r>=0;r=records[r].next) {
            if(records[r].hash==h && records[r].length==len &&
               memcmp(input+records[r].offset,input+start,len)==0) { found=r; break; }
        }
        if(found>=0) { if(records[found].frequency<UINT32_MAX) records[found].frequency++; }
        else {
            if(count==cap) {
                size_t nc=cap*2;
                if(nc<cap || nc>SIZE_MAX/sizeof(word_record_t)) { free(records);free(heads);return -3; }
                word_record_t *nr=(word_record_t*)realloc(records,nc*sizeof(word_record_t));
                if(!nr){free(records);free(heads);return -2;} records=nr;cap=nc;
            }
            records[count]=(word_record_t){h,(uint32_t)start,(uint32_t)len,1,heads[b]};
            heads[b]=(int32_t)count; count++;
        }
    }
    free(heads); if(!count){free(records);return 1;}
    selected_t selected[255]; size_t selected_count=0;
    for(uint32_t r=0;r<(uint32_t)count;r++) {
        uint64_t len=records[r].length, f=records[r].frequency;
        uint64_t gross=f*(len-2), overhead=len+2;
        if(gross<=overhead) continue;
        uint64_t net=gross-overhead; size_t pos=0;
        while(pos<selected_count && !better_selected(input,records,net,r,selected[pos].net,selected[pos].index)) pos++;
        if(pos>=255) continue;
        size_t new_count=selected_count<255?selected_count+1:255;
        for(size_t k=new_count-1;k>pos;k--) selected[k]=selected[k-1];
        selected[pos]=(selected_t){net,r}; selected_count=new_count;
    }
    if(!selected_count){free(records);return 1;}
    int16_t dict_slots[512]; for(size_t k=0;k<512;k++)dict_slots[k]=-1;
    uint32_t dict_hash[255]; size_t prefix_size=6;
    for(size_t id=0;id<selected_count;id++) {
        word_record_t *r=&records[selected[id].index];
        if(r->length>65535u || add_size(&prefix_size,2u+r->length)) { free(records);return -3; }
        dict_hash[id]=r->hash; size_t slot=(size_t)r->hash&511u;
        while(dict_slots[slot]>=0) slot=(slot+1u)&511u;
        dict_slots[slot]=(int16_t)id;
    }
    uint8_t *pre=(uint8_t*)malloc(prefix_size), *out=(uint8_t*)malloc(n?n:1);
    if(!pre||!out){free(pre);free(out);free(records);return -2;}
    size_t pp=0; memcpy(pre+pp,"NWD1",4);pp+=4;
    pre[pp++]=(uint8_t)(selected_count&0xffu); pre[pp++]=(uint8_t)((selected_count>>8)&0xffu);
    for(size_t id=0;id<selected_count;id++) {
        word_record_t *r=&records[selected[id].index];
        pre[pp++]=(uint8_t)(r->length&0xffu);pre[pp++]=(uint8_t)((r->length>>8)&0xffu);
        memcpy(pre+pp,input+r->offset,r->length);pp+=r->length;
    }
    size_t op=0,cursor=0;i=0;
    while(i<n) {
        if(!is_word_byte(input[i])) { i++; continue; }
        size_t start=i; while(i<n && is_word_byte(input[i])) i++;
        size_t len=i-start; if(len<4) continue;
        uint32_t h=word_hash(input+start,len); size_t slot=(size_t)h&511u;int match=-1;
        for(size_t probe=0;probe<512;probe++) {
            int id=dict_slots[slot]; if(id<0) break;
            word_record_t *r=&records[selected[id].index];
            if(dict_hash[id]==h && r->length==len && memcmp(input+r->offset,input+start,len)==0) {match=id;break;}
            slot=(slot+1u)&511u;
        }
        if(match>=0) {
            size_t literal=start-cursor;
            if(literal){memcpy(out+op,input+cursor,literal);op+=literal;}
            out[op++]=0xFF;out[op++]=(uint8_t)match;cursor=i;
        }
    }
    if(cursor<n){memcpy(out+op,input+cursor,n-cursor);op+=n-cursor;}
    free(records); *prefix=pre;*prefix_n=prefix_size;*transformed=out;*transformed_n=op;return 0;
}
void nce_worddict_free_v13(void *p){free(p);}
