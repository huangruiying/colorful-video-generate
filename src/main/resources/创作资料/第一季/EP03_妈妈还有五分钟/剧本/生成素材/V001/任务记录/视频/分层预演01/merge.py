from movie import *
import wave,shutil
out=b/'成片/分层预演01'
out.mkdir(exist_ok=True,parents=True)
lines=[];subs=[];total=0;clips=[];shots=[]
def stamp(t):
 ms=round(t);return '%02d:%02d:%02d,%03d'%(ms//3600000,ms//60000%60,ms//1000%60,ms%1000)
for i,row in enumerate(data):
 j=get(i);d=folder(i);k=row['编号'];path=d/'镜头.mp4'
 t=round(j['目标时长毫秒']*.024)
 shots.append(f'{k}\t{stamp(total*1000/24)}\t{t}\t{path}')
 for a in scene(i):
  if line(a):
   lines.append(line(a))
   subs.append(f"{len(lines)}\n{stamp(total*1000/24+a['开始毫秒'])} --> {stamp(total*1000/24+min(a['结束毫秒'],t*1000/24))}\n{a['人物']}：{line(a)}\n")
 total+=t
 clips.append(path)
dialog=[x['台词原文'] for x in json.load(open(b/'台词清单.json'))['台词']]
print(total,total/24,len(lines),len(dialog),[(x,y) for x,y in zip(lines,dialog) if x!=y][:6])
(out/'对白.srt').write_text('\n'.join(subs))
(out/'时间轴.tsv').write_text('生成段\t开始时间\t帧数\t文件\n'+'\n'.join(shots))
if 'merge' not in sys.argv:sys.exit()
with wave.open(str(out/'混音.wav'),'wb') as dst:
 dst.setparams((1,2,48000,0,'NONE','NONE'))
 for path in clips:
  with wave.open(str(path.with_name('音效.wav')),'rb') as w:dst.writeframes(w.readframes(w.getnframes()))
(out/'拼接清单.txt').write_text(''.join("file '"+str(p.resolve())+"'\nduration %.8f\n"%(round(get(i)['目标时长毫秒']*.024)/24) for i,p in enumerate(clips)))
name='EP03_妈妈还有五分钟_分层预演'
target=out/(name+'.mp4')
subprocess.run(['ffmpeg','-y','-v','error','-f','concat','-safe','0','-i',out/'拼接清单.txt','-i',out/'混音.wav','-i',out/'对白.srt','-map','0:v','-map','1:a','-map','2:s','-vf','setpts=N/(24*TB)','-r','24','-c:v','libx264','-crf','15','-preset','veryfast','-c:a','aac','-c:s','mov_text','-metadata:s:s:0','language=zho','-disposition:s:0','default','-movflags','+faststart',target],check=True)
subprocess.run(['ffmpeg','-v','error','-xerror','-i',target,'-f','null','-'],check=True)
dest=Path(os.environ['DEST'])/'第三集_分层预演01';dest.mkdir(exist_ok=True)
(dest/'分镜').mkdir(exist_ok=True)
for p,r in zip(clips,data):shutil.copy2(p,dest/'分镜'/(r['编号']+'.mp4'))
for p in [target,out/'时间轴.tsv',out/'对白.srt']:shutil.copy2(p,dest/p.name)
