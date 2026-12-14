# Dutch video: concat the rendered parts and add the Dutch voice track (voice_nl.m4a).
import json, subprocess
F = '/home/claude/video/full'
TL = json.load(open(F + '/timeline.json')); P = F + '/parts'
open(P + '/list.txt', 'w').write(''.join(f"file '{P}/{g[0]}.mp4'\n" for g in TL['G']))
subprocess.run(['ffmpeg', '-y', '-loglevel', 'error', '-f', 'concat', '-safe', '0', '-i', P + '/list.txt', '-c', 'copy', P + '/silent.mp4'], check=True)
subprocess.run(['ffmpeg', '-y', '-loglevel', 'error', '-i', P + '/silent.mp4', '-i', F + '/voice_nl.m4a', '-map', '0:v', '-map', '1:a', '-c', 'copy', '-shortest', '-movflags', '+faststart', F + '/uitlegvideo_nl.mp4'], check=True)
