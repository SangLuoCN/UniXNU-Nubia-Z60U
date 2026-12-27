/* Freestanding UFS handoff probe. For NX721J only. This is not XNU. */
#include "survey.h"
#define FB 0xe3940000UL
#define W 1116U
#define H 2480U
#define WHITE 0xfff0f8ffU
#define BLUE 0xff45cbffU
#define GREEN 0xff65ed91U
#define YELLOW 0xffffc756U
#define RED 0xffff5269U
#define DARK 0xff081424U
extern void enable_abort_display(void);
static void rect(unsigned x,unsigned y,unsigned w,unsigned h,uint32_t c) {
    if (x>W || y>H || w>W-x || h>H-y) return;
    volatile uint32_t *f=(volatile uint32_t*)FB;
    for(unsigned j=0;j<h;j++) for(unsigned i=0;i<w;i++)f[(y+j)*W+x+i]=c;
}
static void text(unsigned x,unsigned y,const char *string,uint32_t c) {
    static const char alpha[]="0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ-./ ";
    static const uint8_t glyph[][7]={
{14,17,19,21,25,17,14},{4,12,4,4,4,4,14},{14,17,1,2,4,8,31},{30,1,1,14,1,1,30},{2,6,10,18,31,2,2},
{31,16,16,30,1,1,30},{14,16,16,30,17,17,14},{31,1,2,4,8,8,8},{14,17,17,14,17,17,14},{14,17,17,15,1,1,14},
{14,17,17,31,17,17,17},{30,17,17,30,17,17,30},{15,16,16,16,16,16,15},{30,17,17,17,17,17,30},{31,16,16,30,16,16,31},
{31,16,16,30,16,16,16},{15,16,16,23,17,17,15},{17,17,17,31,17,17,17},{14,4,4,4,4,4,14},{7,2,2,2,18,18,12},
{17,18,20,24,20,18,17},{16,16,16,16,16,16,31},{17,27,21,21,17,17,17},{17,25,25,21,19,19,17},{14,17,17,17,17,17,14},
{30,17,17,30,16,16,16},{14,17,17,17,21,18,13},{30,17,17,30,20,18,17},{15,16,16,14,1,1,30},{31,4,4,4,4,4,4},
{17,17,17,17,17,17,14},{17,17,17,17,17,10,4},{17,17,17,21,21,21,10},{17,17,10,4,10,17,17},{17,17,10,4,4,4,4},
{31,1,2,4,8,16,31},{0,0,0,31,0,0,0},{0,0,0,0,0,6,6},{1,1,2,4,8,16,16},{0}
    };
    for(;*string;string++,x+=42) {
        unsigned n=0;
        while(alpha[n] && alpha[n]!=*string)n++;
        if(!alpha[n])continue;
        for(unsigned j=0;j<7;++j)for(unsigned i=0;i<5;++i)
            if(glyph[n][j]&(16U>>i))rect(x+i*7,y+j*7,7,7,c);
    }
}
static void hex(unsigned x,unsigned y,uint32_t value,uint32_t c) {
    char digits[9];digits[8]=0;
    for(unsigned i=0;i<8;i++)digits[i]="0123456789ABCDEF"[(value>>(28-4*i))&15];
    text(x,y,digits,c);
}
static void line(unsigned y,const char* s,uint32_t col) {
    rect(40,y-10,1036,70,DARK);
    text(60,y,s,col);
    __asm__ volatile("dsb sy" ::: "memory");
}
void display_abort(uint64_t esr) {
    line(1900,"READ ABORT",RED);
    hex(644,1900,(uint32_t)esr,RED);
    line(2090,"PHOTO THEN REBOOT",WHITE);
}
static void progress(unsigned i,uint32_t value,int done) {
    static const char names[][8]={"CAP","VER","HCS","HCE","IS","DBR","RSR","CAP 2","VER 2","HCS 2","HCE 2"};
    unsigned y=660+100*i;
    if(!done) {
        text(62,y,names[i],BLUE);
        text(525,y,"READ",YELLOW);
    } else {
        rect(520,y-4,510,58,DARK);
        hex(525,y,value,WHITE);
        rect(990,y+7,30,30,GREEN);
    }
    __asm__ volatile("dsb sy" ::: "memory");
}
void probe(const uint64_t *args,uint64_t mmfr,uint64_t isar,uint64_t base) {
    if ((uint32_t)args[0]!=0x20002 || args[2]!=base || args[3]!=0x10000000ULL ||
        args[5]!=FB || args[7]!=4464 || args[8]!=W || args[9]!=H || args[10]!=32) return;
    rect(0,160,W,2050,DARK);
    text(60,218,"NX721J / 09 / READ ONLY",WHITE);
    rect(60,300,992,5,BLUE);
    unsigned tg=(mmfr>>20)&15;
    text(60,354,(tg==1||tg==2)?"16K SUPPORTED":"CHECK 16K FIELD",tg==1||tg==2?GREEN:YELLOW);
    hex(720,354,tg,WHITE);
    text(60,454,"ISAR1 LOW",BLUE);
    hex(720,454,(uint32_t)isar,WHITE);
    text(60,555,"UFS HOST 01D84000",BLUE);
    line(1900,"SURVEY START",YELLOW);
    enable_abort_display();
    struct nx721j_snapshot snapshot;
    int state=nx721j_survey((volatile const uint32_t *)NX721J_HCI_PA,NX721J_HCI_BYTES,&snapshot,progress);
    static const char states[][23]={"NO VALID RESPONSE","HOST STATE CHANGED","HOST DISABLED","DEVICE NOT PRESENT","QUEUE BUSY","DEVICE PRESENT"};
    line(1900,states[state],state==NX_PRESENT?GREEN:YELLOW);
    line(1990,"NO STORAGE COMMANDS",BLUE);
    line(2090,"PHOTO THEN REBOOT",WHITE);
}
