#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Run on the PC with Python 3 and Android SDK Platform Tools."""
import hashlib
from pathlib import Path
import secrets
import shutil
import subprocess
import sys
import urllib.request

OLD, NEW = 'dev.idroid.panel', 'dev.idroid.pixel'
SRC = 'fcfbb5dd17a2d5e18e3f730002359be670a4fe24389782486e1a9ee6ee555ee1'
APK = 'b916c4ad1ee9d1f35eca91fd7df0cddbcfb68496cd62475d74b453e08f6e8aeb'
WORKER = 'bb835bcc8d2ff4712fce2ff82d10247875e398ac67fb2a9196e262f8f63f6e86'
URL = 'https://github.com/rolipayr15/iDroid-extendet-pixel-support/releases/download/pixel-0.7.1-4c3b85e/'
HERE = Path(__file__).resolve().parent
ADB = shutil.which('adb') or shutil.which('adb', path=str(HERE))

def adb(*args, data=b''):
    cmd = [ADB, *args]
    p = subprocess.run(cmd, input=data, stdout=subprocess.PIPE)
    out = p.stdout.decode('utf-8', 'replace').strip()
    if p.returncode:
        raise RuntimeError(' '.join(cmd[1:]) + '\n' + out)
    return out

def shell(cmd, data=b''):
    return adb('shell', '-T', cmd, data=data)

def fetch(name, digest):
    local = HERE / name
    if local.is_file():
        data = local.read_bytes()
    else:
        print('Downloading', name, flush=True)
        with urllib.request.urlopen(URL+name, timeout=90) as response:
            data = response.read(26000000)
    if hashlib.sha256(data).hexdigest() != digest:
        raise RuntimeError('SHA-256 mismatch: '+name)
    return data

def verify(pkg, digest):
    path = shell('pm path '+pkg)
    if not path.startswith('package:') or not path.endswith('/base.apk') or '\n' in path:
        raise RuntimeError('Expected one installed APK: '+pkg)
    import shlex
    if shell('sha256sum '+shlex.quote(path[8:])).split()[0] != digest:
        raise RuntimeError('Unexpected APK, stopping: '+pkg)
    shell('run-as '+pkg+' id')

def main():
    if not ADB:
        raise RuntimeError('Put migrate.py in the Android platform-tools folder next to adb.')
    if adb('get-state') != 'device' or shell('am get-current-user') != '0':
        raise RuntimeError('Connect one authorized device in the owner profile.')
    verify(OLD,SRC)
    if 'package:'+NEW not in shell('pm list packages '+NEW).splitlines():
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            apk = Path(d)/'iDroid-4c3b85e.apk'
            apk.write_bytes(fetch(apk.name, APK))
            print('Installing iDroid Pixel alongside iDroid. Check the phone.',flush=True)
            result=adb('install','--no-incremental',str(apk))
            print(result)
            if 'Success' not in result:
                raise RuntimeError('Install failed')
    verify(NEW,APK)
    print('APK verified. Keep both apps closed. Checking storage.',flush=True)
    shell('run-as '+OLD+' sh -c "test -s files/root/sbin/launchd && test -s files/disks/disk0s1"')
    shell('run-as '+NEW+' sh -c "test ! -e files/root && test ! -e files/disks && test ! -e files/device"')
    worker=fetch('pixel-copy-arm64',WORKER)
    print('Saving any open work in iOS is required before proceeding.')
    if input('Stop both apps and copy iOS on the phone? [y/N] ').strip().lower()!='y':
        return
    for pkg in (OLD,NEW):
        shell('am force-stop '+pkg)
    sizes = shell('run-as '+OLD+' du -sk files/root files/disks').splitlines()
    need = sum(int(line.split()[0]) for line in sizes)
    free=int(shell('df -k /data').splitlines()[-1].split()[3])
    print('Free MiB:', free//1024, 'iOS MiB:', need//1024)
    if free < need+3*1024*1024:
        raise RuntimeError('Insufficient free space on the phone.')
    name='pixel-copy-'+secrets.token_hex(12)
    installed=[]
    try:
        for pkg in (OLD,NEW):
            prefix='run-as '+pkg+" sh -c '"
            shell(prefix+'umask 077; set -C; cat > '+name+"'",worker)
            installed.append(pkg)
            out=shell(prefix+'chmod 700 '+name+' && ./'+name+" test'")
            if out!='READY':
                raise RuntimeError('Worker unavailable: '+pkg)
        print('Transferring locally. Keep USB connected. This can take several minutes.',flush=True)
        send="run-as "+OLD+" sh -c 'cd files && ../"+name+" send'"
        receive="run-as "+NEW+" sh -c 'mkdir -p files && cd files && ../"+name+" receive'"
        result=shell(send+' | '+receive)
        if 'PIXEL_IMPORT_OK' not in result:
            raise RuntimeError(result)
        print('Done. Open iDroid Pixel. Original iDroid and its iOS data are still installed.')
    finally:
        for pkg in installed:
            try:
                shell('run-as '+pkg+' rm -f '+name)
            except Exception:
                print('Could not remove temporary helper',name,'from',pkg)

if __name__=='__main__':
    try:
        main()
    except Exception as e:
        print('Stopped:',e,file=sys.stderr)
        sys.exit(1)
