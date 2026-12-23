"""Makes board/assets/vase.npz: the vase on the 3D printer screen.

It is stored as maps instead of pictures: layer number and shade of the outer and the inner wall, for 20 steps of its
60 degree symmetry. That lets the board cut it at any layer and colour it like the filament. Needs numpy.
"""
import math, os
import numpy as np

OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'board', 'assets', 'vase.npz')
W,H,P,LAY=170,170,20,150
SS=3;el=math.radians(24);nt,nz=3600,1500
th=np.linspace(0,2*np.pi,nt,endpoint=False)[None];z=np.linspace(0,1,nz)[:,None]
prof=.60+.26*np.sin(z*3.6+.35)-.10*z;R=lambda t,q:(.60+.26*np.sin(q*3.6+.35)-.10*q)*(1+.105*np.cos(6*(t+q*1.15)))
out=np.zeros((P,4,H,W),'uint8')
hgt=2.15;k=62*SS
for p in range(P):
    a=th+p/P*np.pi/3
    r=R(th,z);x=r*np.cos(a);y=r*np.sin(a)
    e=1e-3;dt=(R(th+e,z)-R(th-e,z))/2/e;dz=(R(th,z+e)-R(th,z-e))/2/e/hgt
    nx=np.cos(a)+dt/r*np.sin(a);ny=np.sin(a)-dt/r*np.cos(a);nn=-dz;L=np.sqrt(nx**2+ny**2+nn**2);nx/=L;ny/=L;nn/=L
    # camera looks along +y, raised by el
    vy,vz=-math.cos(el),math.sin(el);face=ny*vy+nn*vz
    l=np.array([-.55,-.6,.58]);l/=np.linalg.norm(l);h=l+np.array([0,vy,vz]);h/=np.linalg.norm(h)
    lay=np.minimum(LAY-1,(z*LAY).astype(int));ridge=.94+.06*np.cos((z*LAY%1)*2*np.pi)
    for side,sg,(i0,i1) in((0,1,(0,1)),(1,-1,(2,3))):
        d=np.clip(sg*(nx*l[0]+ny*l[1]+nn*l[2]),0,1);sp=np.clip(sg*(nx*h[0]+ny*h[1]+nn*h[2]),0,1)**38
        sh=(.24+.76*d)*ridge+(.42*sp if side==0 else 0)
        if side:sh*=.52
        vis=(face*sg>0);X=(x*k+W*SS/2);Y=(H*SS-26*SS-(z*hgt*math.cos(el))*k*.86+y*-math.sin(el)*k*1.0*-1*-1)
        depth=y*math.cos(el)+0*z
        ok=vis;xi=X[ok].astype(int);yi=(Y+0*x)[ok].astype(int);dd=(depth+0*x)[ok];ly=(lay+0*x)[ok];ss=sh[ok] if sh.shape==x.shape else (sh+0*x)[ok]
        g=(xi>=0)&(xi<W*SS)&(yi>=0)&(yi<H*SS);xi,yi,dd,ly,ss=xi[g],yi[g],dd[g],ly[g],ss[g]
        o=np.argsort(-dd,kind='stable');A=np.full((H*SS,W*SS),255);B=np.zeros((H*SS,W*SS));A[yi[o],xi[o]]=ly[o];B[yi[o],xi[o]]=ss[o]
        A4=A.reshape(H,SS,W,SS).transpose(0,2,1,3).reshape(H,W,-1);B4=B.reshape(H,SS,W,SS).transpose(0,2,1,3).reshape(H,W,-1);m=A4!=255
        cnt=m.sum(-1);out[p,i0]=np.where(cnt>=5,np.where(m,A4,0).sum(-1)/np.maximum(cnt,1),255);out[p,i1]=np.clip(np.where(m,B4,0).sum(-1)/np.maximum(cnt,1)*190,0,255)
np.savez_compressed(OUT,m=out)
print(os.path.getsize(OUT)//1024,'KB')
