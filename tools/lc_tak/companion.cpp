// Copyright (c) 2026 Jonathan Yantis. MIT. Host-only LC companion prototype.
// One isolated instance per endpoint. Test epoch is 2026-12-31 UTC.
#include <libxml/parser.h>
#include <openssl/evp.h>
#include <openssl/crypto.h>
#include <sqlite3.h>
#include <array>
#include <cmath>
#include <cstdio>
#include <cstring>
#include <stdexcept>
#include <string>
#include <memory>
#include <map>
#include <algorithm>
using namespace std;
using Byte=unsigned char;
using Frame=array<Byte,48>;
using Key=array<Byte,32>;
#ifdef LC_WIDTH
enum {FIX=1,CHAT=2,ACK=3,POINT=4,HELP=5,CANCEL=6,DESK=49,ALL=56};
#elif defined(LC_PACKS)
enum {FIX=1,CHAT=2,ACK=3,POINT=4,HELP=5,CANCEL=6,DESK=25,ALL=29};
#else
enum {FIX=1,CHAT=2,ACK=3,POINT=4,HELP=5,CANCEL=6,DESK=13,A=14,B=15,ALL=16};
#endif
static void check(bool ok){ if(!ok) throw runtime_error("rejected"); }
#ifdef LC_WIDTH
static int team(int u){return 50+(u-1)/LC_WIDTH;}
static bool lead(int u){return (u-1)%LC_WIDTH==0;}
#elif defined(LC_PACKS)
static int team(int u){return 26+(u-1)/8;}
static bool lead(int u){return u==1||u==9||u==17;}
#else
static int team(int u){return u<=6?A:B;}
static bool lead(int u){return u==1||u==7;}
#endif
static string uid(int id){return "LC-"+to_string(id);}
static string mid(int id,unsigned seq){return "LC-"+to_string(id)+"-"+to_string(seq);}
static unsigned read32(const Byte* p){
    return p[0]|(unsigned(p[1])<<8)|(unsigned(p[2])<<16)|(unsigned(p[3])<<24);
}
static void put32(Byte* p,unsigned x){for(int i=0;i<4;i++) p[i]=x>>(8*i);}
static unsigned born(const Frame& f){return read32(f.data()+8);}
static unsigned serial(const Frame& f){return read32(f.data()+4);}
static unsigned endtime(const Frame& f){return born(f)+1000*f[12];}
static string stamp(unsigned t){
    char out[36];
    snprintf(out,sizeof(out),"2026-12-31T%02u:%02u:%02u.%03uZ",t/3600000,t/60000%60,t/1000%60,t%1000);
    return out;
}
static string prop(xmlNode* n,const char* name){
    check(n!=nullptr);
    xmlChar *s=xmlGetProp(n,BAD_CAST name);
    check(s!=nullptr);
    string value((char*)s);
    xmlFree(s);
    return value;
}
static xmlNode* child(xmlNode* parent,const char* name){
    check(parent!=nullptr);
    for(auto n=parent->children;n;n=n->next)
        if(xmlStrEqual(n->name,BAD_CAST name)) return n;
    throw runtime_error("missing child");
}
static string bodytext(xmlNode* n){
    auto raw=xmlNodeGetContent(n);
    check(raw!=nullptr);
    string s((char*)raw); xmlFree(raw); return s;
}
static string escape(const string& s){
    auto p=xmlEncodeSpecialChars(nullptr,BAD_CAST s.c_str());
    check(p!=nullptr); string out((char*)p); xmlFree(p); return out;
}
static string format(double x){
    char buf[50]; snprintf(buf,sizeof(buf),"%.7f",x); return buf;
}
static string eventID(const Frame& f){
    if(f[1]==FIX) return uid(f[2]);
    if(f[1]==POINT) return mid(f[2],serial(f));
    return "GeoChat."+uid(f[2])+"."+uid(f[3])+"."+mid(f[2],serial(f));
}
static string cotType(int kind){
    if(kind==FIX) return "a-f-G-U-C";
    if(kind==POINT) return "b-m-p-s-m";
    return "b-t-f";
}
static void parse(const char* text,Frame& f){
    size_t n=strlen(text);
    check(n>0 && n<=4096 && !strstr(text,"<!"));
    unique_ptr<xmlDoc,decltype(&xmlFreeDoc)> doc(xmlReadMemory(text,int(n),nullptr,"UTF-8",
        XML_PARSE_NONET|XML_PARSE_NOERROR|XML_PARSE_NOWARNING),xmlFreeDoc);
    check(doc!=nullptr);
    auto root=xmlDocGetRootElement(doc.get());
    check(root && xmlStrEqual(root->name,BAD_CAST "event") && prop(root,"version")=="2.0");
    int kind=f[1],src=f[2],dst=f[3];
    check(prop(root,"uid")==eventID(f) && prop(root,"type")==cotType(kind));
    check(prop(root,"time")==stamp(born(f)) && prop(root,"stale")==stamp(endtime(f)));
    auto point=child(root,"point"),detail=child(root,"detail");
    auto p=f.data()+16;
    if(kind==FIX||kind==POINT){
        double lat=stod(prop(point,"lat")),lon=stod(prop(point,"lon")),ce=stod(prop(point,"ce"));
        check(abs(lat)<=90 && abs(lon)<=180 && ce>=0 && ce<=254);
        check(prop(child(detail,"contact"),"callsign")==uid(src));
        put32(p,lround(lat*1e7)); put32(p+4,lround(lon*1e7));
        put32(p+8,born(f)); p[12]=serial(f); p[13]=serial(f)>>8;
        p[14]=ceil(ce); p[15]=f[12]; f[13]=16;
    }else{
        auto chat=child(detail,"__chat"),group=child(chat,"chatgrp");
        check(prop(chat,"id")==uid(dst) && prop(chat,"messageId")==mid(src,serial(f)));
        check(prop(group,"uid0")==uid(src) && prop(group,"uid1")==uid(dst));
        check(prop(child(detail,"link"),"uid")==uid(src));
        string s=bodytext(child(detail,"remarks"));
        check(!s.empty() && s.size()<=16);
        check((kind==HELP)==(s=="HELP") && (kind==CANCEL)==(s=="CANCEL"));
        f[13]=s.size(); memcpy(p,s.data(),s.size());
    }
}
static string render(const Frame& f){
    int kind=f[1],src=f[2],dst=f[3];
    auto p=f.data()+16;
    string lat="0",lon="0",ce="9999999",detail;
    if(kind==FIX||kind==POINT){
        check(read32(p+8)==born(f) && p[15]==f[12]);
        lat=format(int32_t(read32(p))/1e7); lon=format(int32_t(read32(p+4))/1e7);
        ce=to_string(p[14]);
        detail="<contact callsign=\""+uid(src)+"\"/>";
    }else{
        check(f[13]>0 && f[13]<=16);
        detail="<__chat id=\""+uid(dst)+"\" messageId=\""+mid(src,serial(f))+
            "\" chatroom=\""+uid(dst)+"\" senderCallsign=\""+uid(src)+"\" groupOwner=\"false\"><chatgrp id=\""+
            uid(dst)+"\" uid0=\""+uid(src)+"\" uid1=\""+uid(dst)+"\"/></__chat><link uid=\""+uid(src)+
            "\" type=\"a-f-G-U-C\" relation=\"p-p\"/><remarks source=\"BAO.F.ATAK."+uid(src)+
            "\" to=\""+uid(dst)+"\" time=\""+stamp(born(f))+"\">"+escape(string((char*)p,f[13]))+"</remarks>";
    }
    return "<?xml version=\"1.0\" encoding=\"UTF-8\"?>\n<event version=\"2.0\" uid=\""+eventID(f)+
        "\" type=\""+cotType(kind)+"\" how=\""+(kind==FIX?"m-g":"h-e")+"\" time=\""+stamp(born(f))+
        "\" start=\""+stamp(born(f))+"\" stale=\""+stamp(endtime(f))+"\" ><point lat=\""+lat+
        "\" lon=\""+lon+"\" hae=\"9999999\" ce=\""+ce+"\" le=\"9999999\"/><detail>"+detail+"</detail></event>";
}
struct SQL {
    sqlite3_stmt* st=nullptr;
    SQL(sqlite3* db,const char* s){check(sqlite3_prepare_v2(db,s,-1,&st,nullptr)==SQLITE_OK);}
    ~SQL(){sqlite3_finalize(st);}
    void num(int index,int value){check(sqlite3_bind_int(st,index,value)==SQLITE_OK);}
    void frame(int index,const Frame& f){check(sqlite3_bind_blob(st,index,f.data(),48,SQLITE_TRANSIENT)==SQLITE_OK);}
    Frame read(int col){
        check(sqlite3_column_bytes(st,col)==48);
        Frame f; memcpy(f.data(),sqlite3_column_blob(st,col),48); return f;
    }
    bool next(){
        int status=sqlite3_step(st); check(status==SQLITE_ROW||status==SQLITE_DONE); return status==SQLITE_ROW;
    }
};
struct Client {
    int id=0, point_limit=2, dm_limit=4;
    sqlite3* db=nullptr;
    map<pair<int,int>,Key> keys;
    map<int,unsigned> latest;
    ~Client(){
        if(db) sqlite3_close(db);
        for(auto& entry:keys) OPENSSL_cleanse(entry.second.data(),32);
    }
    void exec(const char* sql){check(sqlite3_exec(db,sql,nullptr,nullptr,nullptr)==SQLITE_OK);}
    // Fresh directional keys per test. Header fields uniquely identify a packet.
    Frame transform(const Frame& in,bool enc){
        const auto& key=keys.at({in[2],in[3]});
        Frame out=in;
        unique_ptr<EVP_CIPHER_CTX,decltype(&EVP_CIPHER_CTX_free)> ctx(EVP_CIPHER_CTX_new(),EVP_CIPHER_CTX_free);
        auto c=ctx.get(); int n=0;
        check(c && EVP_CipherInit_ex(c,EVP_chacha20_poly1305(),nullptr,key.data(),in.data(),enc)==1);
        check(EVP_CipherUpdate(c,nullptr,&n,in.data(),16)==1);
        check(EVP_CipherUpdate(c,out.data()+16,&n,in.data()+16,16)==1 && n==16);
        if(!enc) check(EVP_CIPHER_CTX_ctrl(c,EVP_CTRL_AEAD_SET_TAG,16,out.data()+32)==1);
        check(EVP_CipherFinal_ex(c,out.data()+32,&n)==1 && n==0);
        if(enc) check(EVP_CIPHER_CTX_ctrl(c,EVP_CTRL_AEAD_GET_TAG,16,out.data()+32)==1);
        return out;
    }
    Frame submit(int kind,int dst,unsigned seq,unsigned time,const char* text){
        check(kind==FIX||kind==CHAT||kind==POINT||kind==HELP||kind==CANCEL);
        check(seq>0 && time<86000000);
        if(kind==FIX || kind==POINT)
            check(id!=DESK && dst==((kind==FIX&&lead(id))?ALL:team(id)));
        else check(id==DESK?(dst>=1&&dst<DESK):dst==DESK);
        Frame f={1,Byte(kind),Byte(id),Byte(dst)};
        put32(f.data()+4,seq); put32(f.data()+8,time); f[12]=kind==FIX?120:180;
        parse(text,f);
        if(kind==FIX){
            check(time>latest[0]); latest[0]=time;
            return transform(f,true);
        }
        SQL exists(db,"SELECT packet FROM sent WHERE seq=?");
        exists.num(1,seq);
        if(exists.next()){
            auto old=exists.read(0),plain=transform(old,false);
            check(!memcmp(plain.data(),f.data(),32)); return old;
        }
        SQL cap(db,"SELECT count(*) FROM sent WHERE confirmed=0 AND stop>? AND attempts<lim");
        cap.num(1,time); check(cap.next() && sqlite3_column_int(cap.st,0)<32);
        auto wire=transform(f,true);
        SQL q(db,"INSERT INTO sent VALUES(?,?,?,?,?,?,0,0)");
        q.num(1,seq); q.frame(2,wire); q.num(3,time); q.num(4,endtime(f));
        q.num(5,kind==POINT?point_limit:dm_limit); q.num(6,kind==CHAT?1:kind==POINT?2:0);
        check(!q.next()); return wire;
    }
    bool poll(unsigned now,Frame& out){
        SQL r(db,"SELECT packet FROM sent WHERE confirmed=0 AND due<=? AND stop>? AND attempts<lim ORDER BY priority,due,seq LIMIT 1");
        r.num(1,now); r.num(2,now);
        if(!r.next()) return false;
        out=r.read(0);
        SQL u(db,"UPDATE sent SET due=?,attempts=attempts+1 WHERE seq=?");
        u.num(1,now+10000); u.num(2,serial(out)); check(!u.next());
        return true;
    }
    int receive(const Frame& wire,unsigned now,Frame& reply,string& xml){
        check(wire[0]==1 && wire[2]!=id && (wire[3]==id||wire[3]>DESK));
        auto f=transform(wire,false);
        if(now<born(f)||now>=endtime(f)) return 0;
        int src=f[2]; unsigned seq=serial(f);
        if(f[1]==ACK){
            SQL q(db,"SELECT packet,confirmed FROM sent WHERE seq=?");
            q.num(1,seq); check(q.next()); auto sent=q.read(0);
            check(sent[3]==src && born(sent)==born(f) && sent[1]!=POINT);
            check(CRYPTO_memcmp(sent.data()+32,f.data()+16,16)==0);
            if(sqlite3_column_int(q.st,1)) return 0;
            SQL u(db,"UPDATE sent SET confirmed=1 WHERE seq=?");
            u.num(1,seq); check(!u.next()); return 3;
        }
        if(f[1]==FIX){
            if(latest[src]>=born(f)) return 0;
            latest[src]=born(f); xml=render(f); return 1;
        }
        SQL q(db,"SELECT packet,reply FROM inbox WHERE src=? AND seq=?");
        q.num(1,src); q.num(2,seq);
        if(q.next()){
            check(q.read(0)==wire);
            if(f[1]==POINT) return 0;
            reply=q.read(1); return 4;
        }
        xml=render(f);
        if(f[1]!=POINT){
            Frame a={1,ACK,Byte(id),Byte(src)};
            put32(a.data()+4,seq); put32(a.data()+8,born(f));
            a[12]=180; a[13]=16;
            memcpy(a.data()+16,wire.data()+32,16);
            reply=transform(a,true);
        }
        // One atomic SQLite statement stores both bytes and the replayable receipt.
        SQL add(db,"INSERT INTO inbox VALUES(?,?,?,?)");
        add.num(1,src); add.num(2,seq); add.frame(3,wire); add.frame(4,reply);
        check(!add.next()); return f[1]==POINT?1:2;
    }
};
extern "C" {
Client* lc_open(int id,const char* path){
    try{
        check(id>=1&&id<=DESK);
        unique_ptr<Client> c(new Client); c->id=id;
        check(sqlite3_open(path,&c->db)==SQLITE_OK);
        c->exec("PRAGMA journal_mode=WAL; PRAGMA synchronous=FULL;"
                "CREATE TABLE IF NOT EXISTS sent(seq INTEGER PRIMARY KEY,packet BLOB,due INTEGER,stop INTEGER,lim INTEGER,priority INTEGER,attempts INTEGER,confirmed INTEGER);"
                "CREATE TABLE IF NOT EXISTS inbox(src INTEGER,seq INTEGER,packet BLOB,reply BLOB,PRIMARY KEY(src,seq));");
        return c.release();
    }catch(...){return nullptr;}
}
int lc_messages(Client* c,int limit){
    if(limit<4 || limit>8) return 0;
    c->dm_limit=limit; return 1;
}
int lc_points(Client* c,int limit){
    if(limit<2 || limit>4) return 0;
    c->point_limit=limit; return 1;
}
void lc_close(Client* c){delete c;}
int lc_key(Client* c,int src,int dst,const Byte* key){
    try{Key k; memcpy(k.data(),key,32); return c->keys.emplace(make_pair(src,dst),k).second;}catch(...){return 0;}
}
int lc_submit(Client* c,int kind,int dst,unsigned seq,unsigned time,const char* text,Byte* out){
    try{auto w=c->submit(kind,dst,seq,time,text); memcpy(out,w.data(),48);return 1;}catch(...){return -1;}
}
int lc_pop(Client* c,unsigned time,Byte* out){
    try{Frame f; if(!c->poll(time,f)) return 0; memcpy(out,f.data(),48);return 1;}catch(...){return -1;}
}
int lc_receive(Client* c,const Byte* data,unsigned time,Byte* ack,char* out){
    try{
        Frame f,a={}; memcpy(f.data(),data,48); string s;
        int code=c->receive(f,time,a,s); check(s.size()<2048);
        memcpy(ack,a.data(),48); memcpy(out,s.c_str(),s.size()+1);return code;
    }catch(...){return -1;}
}
}
