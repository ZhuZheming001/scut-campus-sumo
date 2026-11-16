#!/usr/bin/env python3
"""Build the offline replay and serve it on the local computer only."""
import argparse
from functools import partial
from http.server import SimpleHTTPRequestHandler,ThreadingHTTPServer
from pathlib import Path
import subprocess
import sys


def main():
    ap=argparse.ArgumentParser();ap.add_argument('--port',type=int,default=8878);ap.add_argument('--study',type=Path,default=Path(__file__).resolve().parent);args=ap.parse_args()
    base=args.study.resolve()
    if not (base/'gui/data.js').exists():
        subprocess.run([sys.executable,str(base/'src/build_gui.py'),str(base)],check=True)
    handler=partial(SimpleHTTPRequestHandler,directory=str(base/'gui'))
    try:server=ThreadingHTTPServer(('127.0.0.1',args.port),handler)
    except OSError:server=ThreadingHTTPServer(('127.0.0.1',0),handler)
    print(f'本地 GUI：http://127.0.0.1:{server.server_address[1]}/',flush=True)
    print('Ctrl+C 停止。本服务仅监听本机。',flush=True)
    try:server.serve_forever()
    except KeyboardInterrupt:pass
    finally:server.server_close()


if __name__=='__main__':main()
