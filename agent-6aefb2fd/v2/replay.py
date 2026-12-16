"""Replay with trusted installed scripts and the original plan, never execute an archived run."""
from pathlib import Path
import sys,tempfile
from flow import main,load,sha,require
from verify import verify

def replay(plan,previous):
    verify(previous,True)
    with tempfile.TemporaryDirectory() as tmp:
        dest=Path(tmp)/'fresh'
        main(plan,dest)
        verify(dest,True)
        for name,digest in load(dest/'hashes.json').items():
            require((previous/name).is_file() and sha(previous/name)==digest,'replay difference '+name)
        print('REPLAY MATCH',len(load(dest/'hashes.json')),'artifacts')

if __name__=='__main__':
    replay(*map(Path,sys.argv[1:]))

