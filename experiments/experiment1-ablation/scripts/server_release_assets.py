"""Verify and upload completed public exports. Authorization is read from stdin."""
from __future__ import annotations

import hashlib
import http.client
import json
import os
from pathlib import Path
import socket
import sys
import tarfile
from urllib.parse import quote

ROOT = Path('/home/wang/kitty/LLMBO_Para/exports/experiment1-ablation-20261205')
REPO = 'Li-XuanYi/LLMBO_Para'
ASSETS = ('experiment1-ablation-raw-20261205.tar.gz',
          'experiment1-ablation-metadata-v2-20261205.tar.gz')


def sha(path):
    h = hashlib.sha256()
    with path.open('rb') as stream:
        for data in iter(lambda: stream.read(1024 * 1024), b''):
            h.update(data)
    return h.hexdigest()


def verify(name):
    path = ROOT / name
    manifest = json.loads(path.with_name(name + '.manifest.json').read_text())
    if path.stat().st_size != manifest['bytes'] or sha(path) != manifest['sha256']:
        raise RuntimeError('Archive checksum mismatch: ' + name)
    expected = {r['path']: r for r in manifest['members']}
    count = 0
    links = []
    with tarfile.open(path, 'r|gz') as archive:
        for member in archive:
            if not member.isfile():
                links.append(member.name)
                continue
            ref = expected.pop(member.name)
            h = hashlib.sha256()
            stream = archive.extractfile(member)
            for block in iter(lambda: stream.read(1024 * 1024), b''):
                h.update(block)
            if member.size != ref['bytes'] or h.hexdigest() != ref['sha256']:
                raise RuntimeError('Member checksum mismatch: ' + member.name)
            count += 1
    if expected or links:
        raise RuntimeError(f'Incomplete or linked archive members: {len(expected)} / {len(links)}')
    return {'archive': name, 'bytes': path.stat().st_size, 'sha256': manifest['sha256'],
            'files': count, 'all_member_hashes_verified': True,
            'excluded_count': len(manifest['excluded_paths']),
            'redacted_file_count': len(manifest['credential_redactions']),
            'credential_redactions': sum(r['count'] for r in manifest['credential_redactions'])}


def upload(path, release_id, token, address=None):
    size = path.stat().st_size
    print(json.dumps({'upload_started': path.name, 'bytes': size}), flush=True)
    connection = http.client.HTTPSConnection('uploads.github.com', timeout=180)
    if address:
        # TLS still authenticates uploads.github.com; no system DNS is changed.
        connection._create_connection = lambda address, timeout=180, source_address=None: socket.create_connection(
            (upload_address, 443), timeout, source_address)
        upload_address = address
    endpoint = f'/repos/{REPO}/releases/{release_id}/assets?name={quote(path.name)}'
    connection.putrequest('POST', endpoint)
    connection.putheader('Authorization', 'Bearer ' + token)
    connection.putheader('Accept', 'application/vnd.github+json')
    connection.putheader('X-GitHub-Api-Version', '2022-11-28')
    connection.putheader('User-Agent', 'ablation-archive-uploader')
    connection.putheader('Content-Type', 'application/octet-stream')
    connection.putheader('Content-Length', str(size))
    connection.endheaders()
    sent = 0
    checkpoint = 0
    with path.open('rb') as stream:
        for data in iter(lambda: stream.read(1024 * 1024), b''):
            connection.send(data)
            sent += len(data)
            if sent - checkpoint >= 64 * 1024 * 1024:
                print(json.dumps({'uploading': path.name, 'bytes_sent': sent,
                                  'total_bytes': size}), flush=True)
                checkpoint = sent
    response = connection.getresponse()
    body = response.read()
    if response.status != 201:
        raise RuntimeError(f'GitHub upload failed for {path.name}: HTTP {response.status}; '
                           + body.decode('utf8', errors='replace')[:300])
    result = json.loads(body)
    expected_digest = 'sha256:' + sha(path)
    if result['size'] != size or result.get('digest') not in (None, expected_digest):
        raise RuntimeError('GitHub asset checksum/size mismatch')
    print(json.dumps({'uploaded': path.name, 'size': result['size'],
                      'digest': result.get('digest'), 'asset_id': result['id']}), flush=True)


def main():
    request = json.load(sys.stdin)
    if request.get('operation') == 'verify':
        print(json.dumps({'verification': [verify(name) for name in ASSETS]}), flush=True)
        return
    token = request['token']
    release_id = int(request['release_id'])
    if request.get('background'):
        pid = os.fork()
        if pid:
            print(json.dumps({'background_pid': pid}), flush=True)
            return
        os.setsid()
        log = os.open(str(ROOT / 'release-upload.log'), os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
        os.dup2(log, 1)
        os.dup2(log, 2)
        os.close(log)
    for name in ASSETS:
        upload(ROOT / name, release_id, token, request.get('address'))
        upload(ROOT / (name + '.manifest.json'), release_id, token, request.get('address'))
    print(json.dumps({'status': 'all_uploads_complete'}), flush=True)


if __name__ == '__main__':
    main()
