// Verified delta for the installed NX721J test volume. Volatile Data only.
#pragma once
#define NX10_PREF_PATH "/private/var/mobile/Library/Preferences/.GlobalPreferences.plist"
enum { NX10Old=16265,NX10Start=17,NX10End=16213,NX10New=16342 };
static const unsigned char nx10OldHash[]={242,125,208,210,140,85,253,90,73,149,125,76,38,170,39,143,145,46,170,19,203,241,188,186,192,225,16,161,35,153,183,42};
static const unsigned char nx10NewHash[]={22,45,56,4,255,3,128,148,215,181,84,91,139,21,244,252,78,183,217,47,110,199,33,194,221,132,168,115,100,202,182,186};
static const unsigned char nx10Head[]={98,112,108,105,115,116,48,48,214,1,2,3,4,10,11,5,6,7,8,12,16};
static const unsigned char nx10Tail[]={94,65,112,112,108,101,76,97,110,103,117,97,103,101,115,91,65,112,112,108,101,76,111,99,97,108,101,163,13,14,15,90,122,104,45,72,97,110,115,45,67,78,87,122,104,45,72,97,110,115,82,101,110,85,122,104,95,67,78,0,8,0,21,0,34,0,78,0,124,0,157,0,164,1,18,63,85,63,87,63,89,63,104,63,116,63,120,63,131,63,139,63,142,0,0,0,0,0,0,2,1,0,0,0,0,0,0,0,17,0,0,0,0,0,0,0,0,0,0,0,0,0,0,63,148};

static int nx10Merge(unsigned char *buf,size_t length,size_t capacity) {
    if (!buf || length!=NX10Old || !nx10Digest(buf,length,nx10OldHash) || capacity<NX10New) return 0;
    memmove(buf+sizeof(nx10Head),buf+NX10Start,NX10End-NX10Start);
    memcpy(buf,nx10Head,sizeof(nx10Head));
    memcpy(buf+sizeof(nx10Head)+NX10End-NX10Start,nx10Tail,sizeof(nx10Tail));
    return nx10Digest(buf,NX10New,nx10NewHash);
}
