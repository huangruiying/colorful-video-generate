from extra import *
import shutil
import run
run.act=enrich
def revise(i):
 d=folder(i)
 subprocess.run(['python3',Path(os.environ['S'])/'scripts/video.py','EP03','begin','--id',data[i]['编号'],'--new'],check=True,stdout=subprocess.DEVNULL)
 shutil.copy2(d/'定位.json',folder(i)/'定位.json')
 run.make(i)
if __name__=='__main__':
 with run.ThreadPoolExecutor(3) as pool:list(pool.map(revise,[4,13,17,25,28,30]))
