// SPDX-License-Identifier: GPL-2.0-only
// Optional PC-only libsepol reference build for this exact v30 recovery.
#include <stdio.h>
#include <stdlib.h>
#include <stdint.h>
#include <sepol/policydb/policydb.h>
#define OK(expr) do { if (!(expr)) {fprintf(stderr,"failed at line %d\n",__LINE__);return 1;} } while (0)

static unsigned char src[688310];
static int add(policydb_t *p,const char *klass,const char *const names[]) {
    type_datum_t *s=hashtab_search(p->p_types.table,"recovery");
    type_datum_t *t=hashtab_search(p->p_types.table,"exfat");
    class_datum_t *c=hashtab_search(p->p_classes.table,klass);
    OK(s && t && c && s->flavor==TYPE_TYPE && t->flavor==TYPE_TYPE);
    avtab_key_t key={s->s.value,t->s.value,c->s.value,AVTAB_ALLOWED};
    avtab_datum_t rule={0};
    for (size_t i=0;names[i];++i) {
        perm_datum_t *perm=hashtab_search(c->permissions.table,names[i]);
        if(!perm && c->comdatum)
            perm=hashtab_search(c->comdatum->permissions.table,names[i]);
        OK(perm && perm->s.value>=1 && perm->s.value<=32);
        rule.data|=UINT32_C(1)<<(perm->s.value-1);
    }
    OK(!avtab_search(&p->te_avtab,&key));
    fprintf(stderr,"count %u | source %u | target %u | class %u | allow %u | mask 0x%x\n",
            p->te_avtab.nel,key.source_type,key.target_type,key.target_class,key.specified,rule.data);
    OK(avtab_insert(&p->te_avtab,&key,&rule)==0);
    return 0;
}
int main(void) {
    sepol_policydb_t *db=NULL;
    OK(fread(src,1,sizeof(src),stdin)==sizeof(src) && fgetc(stdin)==EOF && !ferror(stdin));
    OK(sepol_policydb_create(&db)==0 && db);
    OK(!sepol_policydb_from_image(NULL,src,sizeof(src),db));
    policydb_t *p=&db->p;
    OK(p->policyvers==30 && p->policy_type==POLICY_KERN);
    // Directory getattr is inherited already. No create on directories.
    const char *dirs[]={"read","open","search",NULL};
    const char *files[]={"read","open","getattr","map",NULL};
    OK(!add(p,"dir",dirs));
    OK(!add(p,"file",files));
    void *out=NULL;
    size_t len=0;
    OK(sepol_policydb_to_image(NULL,db,&out,&len)==0 && out && len==sizeof(src)+24);
    OK(fwrite(out,1,len,stdout)==len && !fflush(stdout));
    free(out);
    sepol_policydb_free(db);
    return 0;
}
