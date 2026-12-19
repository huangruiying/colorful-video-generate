import cv2 as c,numpy as n,subprocess as sp,wave
from math import *
from pathlib import Path
out=Path('视频/EP03_S09_002_A/本地试片')
base=c.imread('图片/EP03_S09_002_A/首帧_02.png')
face=base.copy()
mask=n.zeros(base.shape[:2],n.uint8)
for x,y,w,h in [(396,207,16,11),(379,162,15,8),(414,162,11,8)]:
 c.ellipse(mask,(x,y),(w,h),0,0,360,255,-1)
face=c.inpaint(face,mask,4,c.INPAINT_TELEA)
for pts in [[(380,196),(411,196),(411,208),(405,218),(386,218),(380,209)],[(365,160),(370,153),(394,160),(394,170),(365,168)],[(404,159),(422,153),(425,166),(404,170)]]:
 c.fillConvexPoly(face,n.array(pts),(170,208,253),lineType=c.LINE_AA)
Y,X=n.mgrid[0:480,0:832].astype('float32')
def ease(t):
 t=n.clip(t,0,1)
 return t*t*(3-2*t)
head=ease((X-303)/18)*ease((457-X)/19)*ease((Y-93)/14)*ease((244-Y)/24)
head*=1-ease((abs(X-382)-43)/7)*ease((17-abs(Y-191))/8)
# 固定挂画和发梢，头部动作从发际线附近逐渐过渡。
head*=ease((Y-131)/36)*ease((X-312)/12)*ease((450-X)/12)
arm=ease((X-312)/24)*ease((466-X)/21)*ease((Y-228)/29)*ease((309-Y)/22)
p=sp.Popen('ffmpeg -loglevel error -y -f rawvideo -pix_fmt bgr24 -s 832x480 -r 24 -i - -c:v libx264 -crf 14 -pix_fmt yuv420p /tmp/mm92fixvideo.mp4'.split(),stdin=sp.PIPE)
for i in range(132):
 t=i/24
 def s(a,b):return ease((t-a)/(b-a))
 def g(a,w):return exp(-((t-a)/w)**2)
 fail=s(1.21,1.36)
 slump=s(1.65,2.28)
 speak=s(2.38,2.65)-s(4.35,5.18)
 tap=sum(g(a,.052) for a in [.16,.39,.69,.89,1.12])
 im=base.copy()
 if fail:
  f=face.copy()
  ink=(23,30,57)
  def oval(x,y,w,h,col,angle=0):
   c.ellipse(f,(round(x*16),round(y*16)),(round(w*16),round(h*16)),angle,0,360,col,-1,c.LINE_AA,4)
  for x,d,w in [(378,-1,11),(415,1,8)]:
   oval(x,158+5*slump-2*speak, w,3.1,ink, d*(12+9*slump))
  a=.85*g(1.48,.28)+sum(v*g(u,.091) for u,v in [(2.57,.7),(2.85,.42),(3.17,.91),(3.55,.65),(3.82,.95),(4.12,.55),(4.43,.42)])
  if a>.09:
   oval(396,206,5+4*a,1+7*a,ink)
   oval(396,206,3.6+4*a,6*a,(44,58,143))
   if a>.36:oval(396,206+4*a,4*a,1.9*a,(119,150,246))
  else:
   c.ellipse(f,(396,209),(8,4),0,202,338,ink,1,c.LINE_AA)
  im=c.addWeighted(im,1-fail,f,fail,0)
 blink=max(g(u,.065) for u in [.51,1.28,2.13,3.44,4.94])
 if blink>.1:
  for x,w in [(378,13),(415,10)]:
   patch=im[170:194,x-w:x+w].copy()
   h=max(1,round(24*(1-blink)))
   im[170:194,x-w:x+w]=(168,207,253)
   y=182-h//2
   if h>4:im[y:y+h,x-w:x+w]=c.resize(patch,(2*w,h))
   else:c.ellipse(im,(x,181),(w-2,3),0,0,180,(20,25,44),2,c.LINE_AA)
 jump=g(1.43,.14)
 dx=3*sin(8*t)*(1-fail)-4*jump-2*slump+3*speak
 dy=2*tap-8*jump+5*slump-4*speak+sin(13*t)*speak
 rot=.027*sin(7*t)*(1-fail)+.065*slump-.09*speak
 mx=X-head*(dx-rot*(Y-189))-arm*(4*sin(10*t)*(1-fail)+2*jump)
 my=Y-head*(dy+rot*(X-383))-arm*(3*tap-8*jump+4*slump+(X-392)*.09*sin(10*t)*(1-fail))
 im=c.remap(im,mx.astype("f"),my.astype("f"),c.INTER_CUBIC)
 assert n.array_equal(im[:131],base[:131])
 p.stdin.write(im.tobytes())
c.imwrite(str(out/'固定背景尾帧.png'),im)
p.stdin.close()
assert p.wait()==0
rate=48000
audio=n.zeros(int(5.5*rate))
def tone(t,d,f,end,vol):
 x=n.arange(int(rate*d))/rate
 phase=2*pi*(x*f+(end-f)*x*x/(2*d))
 z=(n.sin(phase)+.22*n.sin(phase*3))*vol*n.minimum(1,x*220)*(1-x/d)**1.6
 k=int(t*rate)
 audio[k:k+len(z)]+=z
for t,f in zip([.16,.39,.69,.89,1.12],[392,523,659,784,988]):
 tone(t,.18,f,f*1.2,.135)
 tone(t,.049,260,90,.14)
tone(1.27,.95,920,85,.21)
for j,f in enumerate([330,247,196,131]):tone(1.83+j*.16,.45,f,f*.92,.14)

with wave.open('/tmp/mm92fixsound.wav','w') as w:
 w.setparams((1,2,rate,0,'NONE','NONE'))
 w.writeframes((audio*32767).astype('<i2').tobytes())
sp.run(['ffmpeg','-loglevel','error','-y','-i','/tmp/mm92fixvideo.mp4','-i','/tmp/mm92fixsound.wav','-c:v','copy','-c:a','aac','-movflags','+faststart',str(out/'爸爸又掉下去了_固定背景.mp4')],check=True)
