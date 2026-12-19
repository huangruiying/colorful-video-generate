import numpy as np,wave,math
def sound(i,duration,d):
 sr=48000
 s=np.zeros(round(sr*duration))
 def note(t,f,dt=.45,g=.06,end=None):
  start=int(sr*t)
  x=np.arange(max(0,min(len(s)-start,round(dt*sr))))/sr
  phi=2*np.pi*(x*f+(0 if end is None else (end-f)*x*x/(2*dt)))
  s[start:start+len(x)]+=g*(np.sin(phi)+.18*np.sin(2.01*phi))*np.minimum(1,x*320)*np.maximum(0,1-x/dt)**2
 if i==0:
  for t,f in [(.61,1700),(.72,860),(.79,240),(1.61,500)]:note(t,f,.105,.21,f*.23)
 if i in (1,7,8,14,20,29):
  for k in range(6):note([0,.1,0,0,0,0,0,8.66,6.8,0,0,0,0,0,.1,0,0,0,0,0,1.9,0,0,0,0,0,0,0,0,.16][i]+k*.23,148+k%2*45,.125,.082,61)
 if i in (3,15,26):
  for k in range(2 if i!=26 else 4):
   for j,f in enumerate([659,880,987]):note(k*.6+j*.12+(1 if i==15 else .05),f,.21,.095)
 if i in (4,5,6,10):
  for k in range(15):note(.1+k*.14+(k//4)*.5,370+k%5*49,.038,.035,97)
 if i in (11,12,13,14,16,17):
  for k,f in enumerate([523,659,784]):note(.14+k*.21,f,.31,.035)
 if i in (19,20,21,22,23,24,25,26,27,28,31):
  times={19:[4.8,10.6],24:[5.1,7.3],31:[1.27]}.get(i,[])
  for t in times:
   note(t,920,.94,.105,83)
   for j,f in enumerate([330,247,196,131]):note(t+.56+j*.16,f,.4,.069,f*.92)
  stop=1.2 if i==31 else 1.5 if i==27 else duration-.5
  for k,t in enumerate(np.arange(2.4 if i==28 else .16,stop,.24 if i in (24,31) else .54)):
   note(t,[392,523,659,784,988,784,523,660][k%8],.15,.049,760)
   note(t,260,.046,.08,90)
  if i==27:
   for k,f in enumerate([392,493,587,784,988,1174]):note(1.25+k*.15,f,.65,.08)
 if i==30:
  for k,f in enumerate([523,659,784,659,587,523,392,523]):note(18.7+k*.55,f,1.4,.058)
 s[-480:]*=np.linspace(1,0,480)
 with wave.open(str(d/'音效.wav'),'wb') as w:
  w.setparams((1,2,sr,0,'NONE','NONE'));w.writeframes((s*32767).astype('<i2').tobytes())
