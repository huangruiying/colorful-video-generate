from finale import *
from sound import sound
from concurrent.futures import ThreadPoolExecutor
import shutil
c.setNumThreads(1)
def make(i):
 d=folder(i);j=get(i);k=data[i]['编号']
 def track(command,note=''):
  subprocess.run(['python3',Path(os.environ['S'])/'scripts/video.py','EP03',command,'--id',k,'--note',note],check=True,stdout=subprocess.DEVNULL)
 target=d/'镜头.mp4'
 if target.exists():return
 track('stage','已标注五官、动作与道具，正在渲染无配音预演')
 total=round(j['目标时长毫秒']*.024)
 sound(i,total/24,d)
 tmp=d/'渲染中.mp4'
 cmd='ffmpeg -y -v error -f rawvideo -pix_fmt bgr24 -s 832x480 -r 24 -i - -i'.split()+[str(d/'音效.wav')]+ '-threads 2 -c:v libx264 -preset veryfast -crf 14 -pix_fmt yuv420p -c:a aac -b:a 128k -movflags +faststart'.split()+[str(tmp)]
 pics=[]
 with subprocess.Popen(cmd,stdin=subprocess.PIPE) as p:
  for f in range(total):
   im=finale(f/24) if i==31 else act(i,f/24)
   if f in [0,total//4,total//2,3*total//4,total-1]:pics.append(c.resize(im,(312,180)))
   p.stdin.write(im.tobytes())
  p.stdin.close()
  assert p.wait()==0
 c.imwrite(str(d/'抽帧.jpg'),n.hstack(pics))
 tmp.rename(target)
 track('finish')
 print(k,total,flush=True)
if __name__=='__main__':
 with ThreadPoolExecutor(3) as pool:list(pool.map(make,range(32)))
