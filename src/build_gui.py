#!/usr/bin/env python3
"""Package actual processed results as a completely local, offline GUI."""
import argparse,gzip,json
from pathlib import Path

def main():
    ap=argparse.ArgumentParser();ap.add_argument('study',type=Path);args=ap.parse_args();p=args.study.resolve()
    registry=json.loads((p/'output/campus_registry.json').read_text());runs=[]
    for i in [1,2]:
        with gzip.open(p/'output'/f'run_{i:02d}'/'replay_data.json.gz','rt',encoding='utf-8') as file:runs.append(json.load(file))
        assert runs[-1]['report']['ready_for_user_review']
    payload={'registry':registry,'runs':runs}
    text='window.STUDY_DATA='+json.dumps(payload,ensure_ascii=False,separators=(',',':')).replace('<','\\u003c')+';\n'
    (p/'gui/data.js').write_text(text)
    print('Local GUI:',p/'gui/index.html','data_bytes',len(text.encode('utf-8')))

if __name__=='__main__':main()
