#version 330
uniform vec2 size;
uniform float time,phase;
uniform int shot;
uniform sampler2D lettering;
out vec4 color;
const vec3 gold=vec3(1.,.51,.18);
const vec3 ink=vec3(.019,.043,.075);
const vec3 ice=vec3(.16,.29,.38);
float px,night;
vec2 sun;
float hash(vec2 p){
    vec3 a=fract(p.xyx*vec3(.1031,.103,.0973));
    a+=dot(a,a.yzx+33.33);
    return fract((a.x+a.y)*a.z);
}
float noise(vec2 x){
    vec2 p=floor(x), f=fract(x);
    f=f*f*(3.-2.*f);
    return mix(mix(hash(p),hash(p+vec2(1,0)),f.x),
               mix(hash(p+vec2(0,1)),hash(p+1.),f.x),f.y);
}
float cloud(vec2 p){
    float f=0.,a=.52;
    for(int i=0;i<7;i++){
        f+=a*noise(p);
        p=mat2(1.66,1.22,-1.22,1.66)*p+16.;
        a*=.507;
    }
    return f;
}
float sq(float a){return a*a;}
float box(vec2 p,vec2 b){
    vec2 d=abs(p)-b;
    return 1.-smoothstep(-px,px,max(d.x,d.y));
}
float rod(float p,float width){return 1.-smoothstep(width-px,width+px,abs(p));}
float halo(vec2 p,float r){return r*r/(dot(p,p)+r*r);}
float post(float x,float period){return mod(x+period*.5,period)-period*.5;}
vec3 sky(vec2 p){
    float y=max(0.,p.y-.35);
    vec2 delta=p-sun;
    float d=length(delta);
    vec3 low=mix(vec3(1.,.49,.24),vec3(.8,.33,.22),night);
    vec3 high=mix(vec3(.095,.29,.445),vec3(.015,.055,.17),night);
    vec3 c=mix(low,high,smoothstep(0.,.64,y+.083*d));
    c+=vec3(.95,.70,.25)*exp(-5.6*d)*(1.-night);
    vec2 q=vec2(p.x*2.3-time*.013,1.4/(.1+y));
    float m=cloud(q+cloud(q*1.4)*.76);
    float n=cloud(q+vec2(.0,-.094));
    float a=smoothstep(.43,.68,m);
    vec3 vapor=mix(vec3(.235,.24,.36),vec3(.87,.45,.35),exp(-3.*d));
    vapor*=1.-night*.69;
    vapor+=vec3(1.,.56,.285)*max(0.,m-n)*4.*(1.-night);
    c=mix(c,vapor,a*.89);
    c+=vec3(1.,.66,.3)*(.128*exp(-4.*d)+1.25*halo(delta,.043))*(1.-night);
    c+=vec3(2.,1.67,.96)*(1.-smoothstep(.037,.039,d))*(1.-night);
    if(night>.5)c+=step(.997,hash(floor(p*320.)))*smoothstep(.6,.95,p.y)*.4*box(fract(p*320.)-.5,vec2(.15));
    return c;
}
vec3 landscape(vec2 p){
    vec3 c=sky(p);
    float light=exp(-3.7*abs(p.x-sun.x))*(1.-night);
    for(int i=0;i<4;i++){
        float f=float(i);
        float x=p.x+.008*time*f;
        float h=.352+(.219-.041*f)*cloud(vec2(x*2.65,32.+f*3.))+
                .037*noise(vec2(x*6.,f))+.006*noise(vec2(x*222.,f));
        vec3 rock=mix(vec3(.53,.345,.38),vec3(.06,.115,.185),f*.29);
        rock+=gold*light*(.64-.12*f);
        rock*=1.-night*.57;
        c=mix(c,rock,smoothstep(-px,px,h-p.y));
    }
    float x=p.x+.033*time;
    float b=floor(x*91.);
    float h=.34+.045*noise(vec2(b*.13,4.))+.048*pow(hash(vec2(b,9.)),3.);
    if(p.y<h){
        c=ink*1.6+vec3(.19,.11,.105)*(1.-night)+gold*.23*light;
        vec2 grid=vec2(x*303.,p.y*294.);
        float window=step(.8,hash(floor(grid)))*box(fract(grid)-.5,vec2(.21,.27));
        c+=gold*window*(.43+night*.47);
    }
    return c;
}
vec3 river(vec2 p){
    float z=.345-p.y;
    if(z<=0.)return landscape(p);
    vec2 uv=vec2(p.x,.6)/(z+.1);
    float rip=noise(uv*vec2(10.,48.)+time*.8);
    float glint=noise(uv*vec2(5.,81.)-time);
    float dist=abs(p.x-sun.x+(rip-.5)*.6);
    vec3 c=mix(ice*.55,ink,z*1.9)+.064*rip;
    c+=mix(vec3(.67,.29,.095),ice*.58,night)*exp(-5.*dist)*(.46+rip);
    c+=vec3(1.9,1.15,.54)*smoothstep(.6,.87,glint)*exp(-11.*dist)*(1.-night);
    c+=gold*step(.91,rip)*.32;
    return c;
}
vec3 bridge(vec3 c,vec2 p){
    vec2 a=vec2(post(p.x,.26),p.y-.366);
    float h=p.y-.419;
    float truss=max(rod(h+.011,.008),rod(h+.041,.004));
    truss=max(truss,box(a+vec2(0,.21),vec2(.018,.243)));
    truss=max(truss,box(a+vec2(0,.006),vec2(.033,.015)));
    truss=max(truss,rod(abs(post(p.x,.064))+h+.009,.003)*rod(h+.024,.016));
    truss=max(truss,rod(h-.002,.002));
    float x=post(p.x+.03,.317);
    truss=max(truss,rod(x,.00165)*rod(h-.049,.06));
    truss=max(truss,rod(h-.095+.34*abs(x),.0014)*rod(x,.02));
    truss=max(truss,rod(h-.075-.47*sq(abs(x)-.1585),.00056));
    truss=max(truss,rod(h-.069,.0006));
    c=mix(c,ink+.022,truss);
    if(shot!=2)return c;
    float tail=phase*1.62-1.079;
    float u=p.x-tail;
    float k=post(u-.108,.216);
    if(u>0. && u<1.512){
        float body=box(vec2(k,h-.029),vec2(.106,.021));
        vec3 paint=mix(ink,ice*.56,smoothstep(.04,.05,h));
        paint+=gold*.34*rod(h-.049,.0013);
        paint+=gold*.31*rod(h-.015,.001);
        float win=box(vec2(post(k,.021),h-.032),vec2(.007,.007))*rod(k,.087);
        paint+=vec3(1.,.64,.287)*win*(.55+.65*hash(vec2(floor(u/.021),8.)));
        c=mix(c,ink,box(vec2(k,h-.009),vec2(.098,.005)));
        c=mix(c,paint,body);
    }
    c+=vec3(1.3,.08,.012)*halo(vec2(u-.004,h-.024),.005);
    c+=gold*halo(vec2(u-1.512,h-.02),.012);
    return c;
}
vec3 train(vec2 p,vec3 c){
    float x=p.x-time*.59;
    float k=post(x,.56),n=floor((x+.28)/.56);
    vec2 a=vec2(k,p.y-.546);
    float d=length(max(abs(a)-vec2(.186,.145),0.))-.037;
    float steel=noise(vec2(p.y*900.,x*12.));
    vec3 body=ink*.75+ice*(.12+.1*steel);
    body+=ice*.45*rod(p.y-.241,.043)+gold*.17*rod(p.y-.288,.002);
    body+=ice*.27*rod(p.y-.817,.017);
    body+=gold*.18*rod(d-.012,.002);
    body+=ice*.57*rod(d-.02,.003);
    body=mix(body,ink*.6,rod(d,.009));
    body*=1.-.48*rod(abs(k)-.272,.001);
    vec3 inside=mix(vec3(.37,.156,.064),vec3(1.,.65,.26),smoothstep(-.18,.2,a.y));
    inside+=vec3(1.,.83,.54)*box(a-vec2(.0,.12),vec2(.14,.009));
    inside*=1.-.74*box(a+vec2(.0,.009),vec2(.155,.089));
    for(int i=0;i<3;i++){
        vec2 pt=a-vec2(float(i)*.16-.16,-.178+hash(vec2(n,float(i)))*.035);
        inside=mix(inside,ink,1.-smoothstep(.02,.024,length(max(abs(pt)-vec2(.042,.086),0.))));
    }
    vec3 glass=mix(inside,c,.46);
    glass+=gold*.55*halo(p-sun,.11);
    glass*=1.-.54*rod(k+.115,.004);
    vec3 outc=mix(body,glass,1.-smoothstep(-.002,.002,d));
    outc+=gold*exp(-5.*abs(p.x-sun.x))*(.15+.1*steel)*(.7+.3*sin(p.y*49.));
    return outc;
}

vec3 platform(vec3 c,vec2 p){
    vec2 a=vec2(p.x+time*.016,p.y);
    float lampX=post(a.x-.46,.79);
    vec2 lamp=vec2(lampX,p.y-.625);
    vec3 metal=ink*.59+vec3(.013,.005,.003);
    float ground=.255;
    if(p.y<ground){
        float z=ground-p.y;
        float x=(a.x-sun.x)/(.45+z*3.);
        float value=noise(vec2(x*140.,p.y*520.));
        float wet=noise(vec2(x*3.,p.y*31.))*.8+value*.2;
        float light=exp(-abs(x)*4.)*(.52+value)*smoothstep(.16,.61,wet);
        c=ink+ice*(wet*.29+.07)+gold*(1.-night)*light;
        c+=gold*(night+.23)*exp(-10.*abs(lampX))*(.15+.65*wet);
        c*=1.-.61*max(rod(post(x,.42),.004),rod(post(1./(z+.21),.46),.007));
        c+=gold*.32*rod(z-.022,.005);
        c*=1.-.55*rod(z-.006,.002);
    }
    // Safety fence, power lines and the line of platform lights.
    float grate=max(rod(post(a.x,.145),.0028),rod(post(a.x,.029),.0011));
    float fence=max(grate*rod(p.y-.31,.057),max(rod(p.y-.368,.003),rod(p.y-.283,.002)));
    c=mix(c,metal*1.62,fence);
    c=mix(c,metal,max(box(lamp+vec2(.038,.175),vec2(.0036,.197)),
        max(box(lamp-vec2(-.012,.018),vec2(.03,.003)),
            box(lamp-vec2(0,.008),vec2(.024,.007)))));
    c+=vec3(1.,.65,.29)*(.46+.71*night)*(halo(lamp,.017)+box(lamp,vec2(.02,.0035)));
    vec2 b=a-vec2(-.28,.16);
    // Slats, specular edges and shadows on wet paving.
    float shadow=box(b-vec2(-.09,-.027),vec2(.365,.019));
    shadow=max(shadow,rod(abs(b.x-1.65*b.y)-.23,.013)*rod(b.y+.08,.08));
    c=mix(c,metal*.49,shadow*.77);
    for(int i=0;i<4;i++){
        vec2 r=b-vec2(0.,.138+.033*float(i));
        c=mix(c,metal+vec3(.027,.012,.007)*noise(r*vec2(39,770)),box(r,vec2(.30,.014)));
        c+=gold*box(r-vec2(.0,.013),vec2(.3,.001))*.33*(1.-night);
    }
    float frame=box(b-vec2(0.,.092),vec2(.302,.013));
    frame=max(frame,box(vec2(abs(b.x)-.23,b.y-.125),vec2(.010,.125)));
    frame=max(frame,box(vec2(abs(b.x)-.23,b.y-.008),vec2(.027,.009)));
    frame=max(frame,box(vec2(abs(b.x)-.277,b.y-.128),vec2(.006,.04)));
    c=mix(c,metal*.76,frame);
    c+=gold*box(b-vec2(.0,.105),vec2(.3,.001))*.45;
    // Canopy, trusses and a hanging fluorescent fixture.
    float col=post(a.x+.651,1.34);
    float roof=.839+.016*post(a.x,.06);
    float eave=max(step(roof,p.y),rod(p.y-.825,.007));
    float girder=max(rod(col,.032)*step(.123,p.y),
        rod(abs(col)-.99*p.y+.615,.012)*rod(p.y-.725,.115));
    girder=max(girder,box(vec2(col,p.y-.179),vec2(.047,.068)));
    girder=max(girder,box(vec2(col,p.y-.773),vec2(.064,.043)));
    girder=max(girder,box(vec2(col,p.y-.81),vec2(.125,.009)));
    c=mix(c,metal*.7,max(eave,girder));
    c+=ice*.17*rod(abs(col)-.026,.002)*rod(p.y-.49,.258);
    c+=gold*.18*rod(col-.033,.001)*rod(p.y-.49,.242);
    for(int i=0;i<3;i++){
        float cx=post(a.x+.22,1.34);
        c=mix(c,metal*.5,rod(p.y-.77-float(i)*.021-.11*cx*cx,.0012));
    }
    vec2 fixture=a-vec2(-.28,.745);
    c=mix(c,metal,max(box(fixture-vec2(.0,.013),vec2(.128,.009)),
                       box(vec2(abs(fixture.x)-.081,fixture.y-.05),vec2(.002,.04))));
    c+=vec3(1.,.76,.43)*(.4+night)*(box(fixture,vec2(.12,.003))+
           .59*halo(fixture*vec2(.16,1.),.016)+.14*halo(fixture*vec2(.6,1.),.101));
    return c;
}
void main(){
    vec2 uv=gl_FragCoord.xy/size;
    uv.y=1.-uv.y;
    vec2 p=(uv-.5)*vec2(size.x/size.y,1.);
    px=1./size.y;
    night=shot==3?1.:0.;
    p*=1.-phase*.034;
    p+=vec2(.023*(phase-.5),.5);
    sun=vec2((shot==2?-.19:.308)*min(1.,size.x/size.y),shot==2?.536:.535);
    vec3 c=river(p);
    if(shot==2)c=bridge(c,p);
    if(shot==1)c=train(p,c);
    if(shot==0 || shot==3)c=platform(c,p);
    if(shot!=3){
        vec2 d=p-sun;
        c+=vec3(1.,.44,.13)*(.115*halo(d,.24)+.092*halo(d*vec2(.061,1.),.016));
        c+=vec3(.075,.177,.177)*halo(p+sun-vec2(.0,1.),.058)*.29;
        float rays=noise(vec2(atan(d.y,d.x)*22.,time*.12));
        c+=gold*.084*rays*exp(-4.*length(d));
    }
    if(shot!=1){
        for(int i=0;i<3;i++){
            float id=float(i);
            vec2 grid=vec2(11.+id*13.);
            vec2 q=p*grid+vec2(-.54,.26)*time+id*14.;
            vec2 dotp=fract(q)-.5;
            float seed=hash(floor(q));
            dotp+=.245*vec2(sin(42.*seed+time),cos(37.*seed+time));
            c+=vec3(1.,.67,.35)*step(.936,seed)*(.5+.46*cos(seed*61.+time*2.))*
                (1.-smoothstep(.0,.23,length(dotp)))*halo(dotp,.023);
        }
    }
    // Film shoulder, vignetting and fine-grained dither.
    c=max(c,0.);
    c=c*(1.44*c+.18)/(c*(1.31*c+.55)+.115);
    c=pow(c,vec3(.87,.83,.795));
    c*=1.-.81*dot(uv-.5,uv-.5);
    c*=1.-.37*smoothstep(.25,.45,.5-uv.y);
    c+=(hash(gl_FragCoord.xy+mod(floor(time*24.),51.))-.5)*.025;
    vec4 caption=texture(lettering,gl_FragCoord.xy/size);
    c=mix(c,caption.rgb,caption.a*smoothstep(.03,.12,phase)*(1.-smoothstep(.8,.94,phase)));
    color=vec4(c,1.);
}
