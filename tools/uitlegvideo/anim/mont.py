import json,sys,subprocess,os
L=sys.argv[1];TL=json.load(open(f'timeline_{L}.json'));A={int(k):v for k,v in TL['A'].items()};d={int(k):v for k,v in TL['d'].items()}
ts=[A[1]+d[1]-0.3,A[2]+d[2]-0.3,A[3]+d[3]-1,A[4]+d[4]+0.8,A[5]+d[5]-0.5,A[6]+d[6]-1.5,A[7]+d[7]-0.6,A[8]+d[8]+1.0,A[9]+d[9]+1.0,A[10]+d[10]+1.5,A[11]+6.5,A[11]+d[11]+1.5]
ts=[round(t,2) for t in ts]
subprocess.run(['python3','stills.py']+[str(t) for t in ts],env=dict(os.environ,VLANG=L),check=True)
fs=[f'st_{L}_{t:06.2f}.jpg' for t in ts]
subprocess.run(['ffmpeg','-y','-loglevel','error']+sum([['-i',f] for f in fs],[])+['-filter_complex',''.join(f'[{i}]scale=640:360[s{i}];' for i in range(12))+''.join(f'[s{i}]' for i in range(12))+'xstack=inputs=12:layout='+'|'.join(f'{(i%3)*640}_{(i//3)*360}' for i in range(12)),f'/tmp/mont_{L}.jpg'],check=True)
print(ts)
