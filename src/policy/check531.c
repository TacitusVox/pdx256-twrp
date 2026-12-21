// SPDX-License-Identifier: GPL-2.0-only
// Inspect a supplied recovery binary in process memory only.
#define _GNU_SOURCE
#include <stdio.h>
#include <stdint.h>
#include <sepol/sepol.h>
#include <sepol/policydb/policydb.h>
#include <sepol/policydb/services.h>
#include <sepol/kernel_to_conf.h>
#include <string.h>

#define OK(expr) do {if (!(expr)) {fprintf(stderr,"check failed at %d\n", __LINE__);return 1;}} while(0)
static unsigned char src[688335];

static int permits(sepol_security_id_t s,sepol_security_id_t t,
                   const char *klass,const char *const names[]) {
    sepol_security_class_t c=0;
    struct sepol_av_decision a={0};
    OK(!sepol_string_to_security_class(klass,&c));
    OK(!sepol_compute_av(s,t,c,UINT32_MAX,&a));
    for (size_t i=0;names[i];++i) {
        sepol_access_vector_t bit=0;
        OK(!sepol_string_to_av_perm(c,names[i],&bit) && bit && (a.allowed & bit));
    }
    return 0;
}

int main(void) {
    size_t n=fread(src,1,sizeof(src),stdin);
    OK((n==688310 || n==688334) && feof(stdin) && !ferror(stdin));
    FILE *input=fmemopen(src,n,"rb");
    OK(input && !sepol_set_policydb_from_file(input) && !fclose(input));
    sepol_security_id_t s=0,t=0,blk=0,tmp=0,created=0;
    const char source[]="u:r:recovery:s0", target[]="u:object_r:exfat:s0";
    const char block[]="u:object_r:block_device:s0", tmpfs[]="u:object_r:tmpfs:s0";
    OK(!sepol_context_to_sid(source,sizeof(source),&s));
    OK(!sepol_context_to_sid(target,sizeof(target),&t));
    OK(!sepol_context_to_sid(block,sizeof(block),&blk));
    OK(!sepol_context_to_sid(tmpfs,sizeof(tmpfs),&tmp));
    const char *classes[]={"dir","file","lnk_file","filesystem"};
    for (size_t i=0;i<sizeof(classes)/sizeof(classes[0]);++i) {
        sepol_security_class_t c=0;
        struct sepol_av_decision a={0};
        OK(!sepol_string_to_security_class(classes[i],&c));
        OK(!sepol_compute_av(s,t,c,UINT32_MAX,&a));
        printf("%08x%c",a.allowed,i==3?'\n':' ');
    }
    sepol_security_class_t file=0;
    OK(!sepol_string_to_security_class("file",&file));
    OK(!sepol_transition_sid(s,t,file,&created) && created==t);
    const char *fs[]={"mount","remount","unmount","getattr",NULL};
    const char *assoc[]={"associate",NULL};
    const char *dir[]={"read","write","create","open","getattr","search","add_name","remove_name","rmdir","mounton",NULL};
    const char *read[]={"open","read","getattr",NULL};
    OK(!permits(s,t,"filesystem",fs));
    OK(!permits(created,t,"filesystem",assoc));
    OK(!permits(s,tmp,"dir",dir));
    OK(!permits(s,blk,"blk_file",read));
    sepol_policydb_t *db=NULL;
    OK(!sepol_policydb_create(&db) && db);
    OK(!sepol_policydb_from_image(NULL,src,n,db));
    OK(!sepol_kernel_policydb_to_conf(stdout,&db->p) && !fflush(stdout));
    sepol_policydb_free(db);
    return 0;
}
