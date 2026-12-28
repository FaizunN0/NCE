#include "nce_bmtf_v13.h"
#include <limits.h>
#include <stdlib.h>
#include <string.h>

static int reserve(uint8_t **p, size_t *cap, size_t need) {
    if (need <= *cap) return 0;
    size_t nc = *cap ? *cap : 1024;
    while (nc < need) {
        if (nc > SIZE_MAX / 2) return -1;
        nc *= 2;
    }
    uint8_t *q = (uint8_t *)realloc(*p, nc);
    if (!q) return -1;
    *p = q;
    *cap = nc;
    return 0;
}
static int put_byte(uint8_t **p,size_t*n,size_t*cap,uint8_t b){if(reserve(p,cap,*n+1))return -1;(*p)[(*n)++]=b;return 0;}
static int put_varint(uint8_t **p,size_t*n,size_t*cap,uint32_t v){while(v>=128){if(put_byte(p,n,cap,(uint8_t)((v&127u)|128u)))return -1;v>>=7;}return put_byte(p,n,cap,(uint8_t)v);}

int nce_bmtf_transform_v13(const uint8_t *s,size_t n,uint8_t **prefix,size_t*prefix_n,uint8_t**trans,size_t*trans_n){
    if((!s&&n)||!prefix||!prefix_n||!trans||!trans_n)return -1;
    *prefix=NULL;*prefix_n=0;*trans=NULL;*trans_n=0;
    if(n<64||n>UINT32_MAX)return 1;
    /* Four O(n) suffix/class arrays; count workspace grows only to active classes. */
    if(n>4u*1024u*1024u)return 1;
    uint32_t *p=(uint32_t*)malloc(n*sizeof(uint32_t));
    uint32_t *pn=(uint32_t*)malloc(n*sizeof(uint32_t));
    uint32_t *c=(uint32_t*)malloc(n*sizeof(uint32_t));
    uint32_t *cn=(uint32_t*)malloc(n*sizeof(uint32_t));
    size_t cnt_cap=256;
    uint32_t *cnt=(uint32_t*)calloc(cnt_cap,sizeof(uint32_t));
    uint8_t *last=(uint8_t*)malloc(n);
    uint8_t *mtf_rle=NULL;size_t out_n=0,out_cap=0;
    if(!p||!pn||!c||!cn||!cnt||!last){free(p);free(pn);free(c);free(cn);free(cnt);free(last);return -2;}

    for(size_t i=0;i<256;i++)cnt[i]=0;
    for(size_t i=0;i<n;i++)cnt[s[i]]++;
    uint32_t sum=0;for(size_t i=0;i<256;i++){uint32_t x=cnt[i];cnt[i]=sum;sum+=x;}
    for(size_t i=0;i<n;i++)p[cnt[s[i]]++]=(uint32_t)i;
    uint32_t classes=1;c[p[0]]=0;
    for(size_t i=1;i<n;i++){if(s[p[i]]!=s[p[i-1]])classes++;c[p[i]]=classes-1;}

    for(size_t len=1;len<n;){
        for(size_t i=0;i<n;i++)pn[i]=p[i]>=(uint32_t)len?p[i]-(uint32_t)len:(uint32_t)(p[i]+n-len);
        if ((size_t)classes > cnt_cap) {
            size_t new_cap = cnt_cap;
            while (new_cap < (size_t)classes) {
                if (new_cap > SIZE_MAX / 2u) goto oom;
                new_cap *= 2u;
            }
            if (new_cap > SIZE_MAX / sizeof(uint32_t)) goto oom;
            uint32_t *grown = (uint32_t *)realloc(cnt, new_cap * sizeof(uint32_t));
            if (!grown) goto oom;
            cnt = grown;
            cnt_cap = new_cap;
        }
        memset(cnt,0,classes*sizeof(uint32_t));
        for(size_t i=0;i<n;i++)cnt[c[pn[i]]]++;
        uint32_t acc=0;for(uint32_t i=0;i<classes;i++){uint32_t x=cnt[i];cnt[i]=acc;acc+=x;}
        for(size_t i=0;i<n;i++){uint32_t x=pn[i];p[cnt[c[x]]++]=x;}
        cn[p[0]]=0;uint32_t new_classes=1;
        for(size_t i=1;i<n;i++){
            uint32_t cur=p[i],prev=p[i-1];
            uint32_t cur2=(uint32_t)(((size_t)cur+len)%n),prev2=(uint32_t)(((size_t)prev+len)%n);
            if(c[cur]!=c[prev]||c[cur2]!=c[prev2])new_classes++;
            cn[cur]=new_classes-1;
        }
        uint32_t *tmp=c;c=cn;cn=tmp;classes=new_classes;
        if(classes==(uint32_t)n)break;
        if(len>n/2)break;
        len*=2;
    }

    uint32_t primary=0;
    for(size_t i=0;i<n;i++){uint32_t start=p[i];if(start==0)primary=(uint32_t)i;last[i]=s[start==0?n-1:start-1];}

    uint8_t list[256];for(unsigned i=0;i<256;i++)list[i]=(uint8_t)i;
    for(size_t i=0;i<n;){
        uint8_t b=last[i];unsigned idx=0;while(idx<256&&list[idx]!=b)idx++;if(idx==256){free(p);free(pn);free(c);free(cn);free(cnt);free(last);free(mtf_rle);return -3;}
        if(idx){memmove(list+1,list,idx);list[0]=b;}
        if(idx==0){
            size_t run=1;
            while(i+run<n){uint8_t x=last[i+run];unsigned j=0;while(j<256&&list[j]!=x)j++;if(j!=0)break;run++;}
            if(run>=2){if(put_byte(&mtf_rle,&out_n,&out_cap,0xFF)||put_byte(&mtf_rle,&out_n,&out_cap,0x01)||put_varint(&mtf_rle,&out_n,&out_cap,(uint32_t)run))goto oom;i+=run;continue;}
            if(put_byte(&mtf_rle,&out_n,&out_cap,0))goto oom;
        }else if(idx==255){if(put_byte(&mtf_rle,&out_n,&out_cap,0xFF)||put_byte(&mtf_rle,&out_n,&out_cap,0x00))goto oom;}
        else if(put_byte(&mtf_rle,&out_n,&out_cap,(uint8_t)idx))goto oom;
        i++;
    }
    if(out_n>UINT32_MAX)goto oom;
    uint8_t *pre=(uint8_t*)malloc(16);
    if(!pre)goto oom;
    memcpy(pre,"NBM1",4);
    for(unsigned j=0;j<4;j++){pre[4+j]=(uint8_t)(((uint32_t)n>>(8*j))&255u);pre[8+j]=(uint8_t)((primary>>(8*j))&255u);pre[12+j]=(uint8_t)(((uint32_t)out_n>>(8*j))&255u);}
    free(p);free(pn);free(c);free(cn);free(cnt);free(last);
    *prefix=pre;*prefix_n=16;*trans=mtf_rle;*trans_n=out_n;return 0;
oom:
    free(p);free(pn);free(c);free(cn);free(cnt);free(last);free(mtf_rle);return -2;
}
void nce_bmtf_free_v13(void*p){free(p);}


int nce_bmtf_inverse_v13(const uint8_t *transformed,size_t transformed_size,
                         size_t raw_size,uint32_t primary,
                         uint8_t **output,size_t *output_size){
    if((!transformed&&transformed_size)||!output||!output_size)return -1;
    *output=NULL;*output_size=0;
    if(raw_size>UINT32_MAX||primary>=raw_size)return -2;
    uint8_t *last=(uint8_t*)malloc(raw_size?raw_size:1);
    uint32_t *lf=(uint32_t*)malloc((raw_size?raw_size:1)*sizeof(uint32_t));
    uint8_t *out=(uint8_t*)malloc(raw_size?raw_size:1);
    if(!last||!lf||!out){free(last);free(lf);free(out);return -3;}
    uint8_t table[256];for(unsigned i=0;i<256;i++)table[i]=(uint8_t)i;
    size_t ip=0,op=0;
    while(ip<transformed_size){
        uint8_t idx=transformed[ip++];
        if(idx==0xFF){
            if(ip>=transformed_size)goto malformed;
            uint8_t tag=transformed[ip++];
            if(tag==0){
                uint8_t value=table[255];if(op>=raw_size)goto malformed;last[op++]=value;
                memmove(table+1,table,255);table[0]=value;
            }else if(tag==1){
                uint32_t run=0;unsigned shift=0;uint8_t b;
                do{if(ip>=transformed_size||shift>28)goto malformed;b=transformed[ip++];run|=(uint32_t)(b&127u)<<shift;shift+=7;}while(b&128u);
                if(run<2||run>raw_size-op)goto malformed;
                memset(last+op,table[0],run);op+=run;
            }else goto malformed;
        }else{
            if(op>=raw_size)goto malformed;
            uint8_t value=table[idx];last[op++]=value;
            if(idx){memmove(table+1,table,idx);table[0]=value;}
        }
    }
    if(op!=raw_size)goto malformed;
    uint32_t counts[256]={0},starts[256],seen[256]={0},sum=0;
    for(size_t i=0;i<raw_size;i++)counts[last[i]]++;
    for(unsigned i=0;i<256;i++){starts[i]=sum;sum+=counts[i];}
    for(size_t i=0;i<raw_size;i++){uint8_t b=last[i];lf[i]=starts[b]+seen[b]++;}
    uint32_t row=primary;
    for(size_t j=raw_size;j>0;j--){if(row>=raw_size)goto malformed;out[j-1]=last[row];row=lf[row];}
    free(last);free(lf);*output=out;*output_size=raw_size;return 0;
malformed:
    free(last);free(lf);free(out);return -4;
}
