"""Use encrypted SSH stdin for transient GitHub upload authorization."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import subprocess
import sys


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--verify', action='store_true')
    parser.add_argument('--release-id', type=int)
    parser.add_argument('--address', help='Verified uploads.github.com IPv4, without changing DNS')
    parser.add_argument('--background', action='store_true')
    args = parser.parse_args()
    request = {'operation': 'verify' if args.verify else 'upload'}
    if not args.verify:
        if args.release_id is None:
            parser.error('--release-id is required for uploads')
        request['release_id'] = args.release_id
        request['address'] = args.address
        request['background'] = args.background
        request['token'] = subprocess.run(['gh', 'auth', 'token'], check=True,
                                           capture_output=True, text=True).stdout.strip()
    command = ['ssh', '-T', '-o', 'BatchMode=yes', '-o', 'ConnectTimeout=15',
               '-o', 'IPQoS=none', '-o', 'ServerAliveInterval=15',
               '-o', 'ServerAliveCountMax=4']
    command += ['107',
               'python3 /home/wang/kitty/LLMBO_Para/exports-release-assets-experiment1.py']
    result = subprocess.run(command, input=json.dumps(request), text=True,
                            encoding='utf8', capture_output=True, timeout=1800)
    if result.returncode:
        print(result.stderr[-3000:], file=sys.stderr)
        raise SystemExit(result.returncode)
    print(result.stdout, end='', flush=True)
    if args.verify:
        verification = json.loads(result.stdout)
        target = Path(__file__).resolve().parent / 'LLMBO_Para/experiments/experiment1-ablation/archives'
        target.mkdir(parents=True, exist_ok=True)
        (target / 'server-export-verification.json').write_text(
            json.dumps(verification, indent=2) + '\n', encoding='utf8')


if __name__ == '__main__':
    main()
