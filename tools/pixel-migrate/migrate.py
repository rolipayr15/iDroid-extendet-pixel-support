#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Для переноса на Pixel запустите в Termux python migrate.py --phone."""
import argparse
import tempfile
import hashlib
from pathlib import Path
import secrets
import shutil
import subprocess
import sys
import urllib.request

OLD, NEW = 'dev.idroid.panel', 'dev.idroid.pixel'
SRC = 'fcfbb5dd17a2d5e18e3f730002359be670a4fe24389782486e1a9ee6ee555ee1'
APK = 'cb19ddc8a33fdff290c1ea934c9dcca406b9f5f6099c134672ed4131dd3d1cc4'
WORKER = 'bb835bcc8d2ff4712fce2ff82d10247875e398ac67fb2a9196e262f8f63f6e86'
URL = 'https://github.com/rolipayr15/iDroid-extendet-pixel-support/releases/download/pixel-0.11.0-959b989/'
HERE = Path(__file__).resolve().parent
ADB = shutil.which('adb') or shutil.which('adb', path=str(HERE))

serial = None

def loopback(value):
    s = value.strip()
    if not s.isascii() or not s.isdecimal() or not 1 <= int(s) <= 65535:
        raise ValueError('Нужны только цифры порта после двоеточия.')
    return '127.0.0.1:' + str(int(s))

def connect_phone():
    global serial
    print('Открой Termux и настройки беспроводной отладки в режиме разделённого экрана.')
    print('Нажми «Подключить устройство с помощью кода». Не закрывай окно с кодом.')
    print('Если Termux уже сопряжён с этим телефоном, нажми Enter.')
    pair = input('Порт из окна с шестизначным кодом (только цифры) или Enter: ').strip()
    if pair:
        peer = loopback(pair)
        print('Введи код только здесь, в приглашении adb.')
        subprocess.run([ADB, 'pair', peer], check=True)
    target = loopback(input('Порт со строки «IP-адрес и порт» на главной странице беспроводной отладки: '))
    subprocess.run([ADB, 'connect', target], check=True)
    serial = target

def adb(*args, data=b''):
    cmd = [ADB] + (['-s',serial] if serial else []) + list(args)
    p = subprocess.run(cmd, input=data, stdout=subprocess.PIPE)
    out = p.stdout.decode('utf-8', 'replace').strip()
    if p.returncode:
        raise RuntimeError(' '.join(cmd[1:]) + '\n' + out)
    return out

def shell(cmd, data=b''):
    return adb('shell', '-T', cmd, data=data)

def assets():
    return (('iDroid-959b989.apk', APK), ('pixel-copy-arm64', WORKER))

def fetch(name, digest, offline=False):
    local = HERE / name
    if local.is_file():
        data = local.read_bytes()
        if hashlib.sha256(data).hexdigest() == digest:
            return data
        del data
    if offline:
        raise RuntimeError(f'{name} отсутствует или повреждён. С интернетом выполни python {Path(sys.argv[0]).name} --download')
    print('Скачиваю', name, flush=True)
    with urllib.request.urlopen(URL+name, timeout=90) as response:
        data = response.read(128 * 1024 * 1024)
    if hashlib.sha256(data).hexdigest() != digest:
        raise RuntimeError('Не совпадает SHA-256: '+name)
    with tempfile.TemporaryDirectory(dir=HERE) as tmp:
        staged = Path(tmp) / name
        staged.write_bytes(data)
        staged.replace(local)
    return data

def prepare(offline):
    for name, digest in assets():
        fetch(name, digest, offline=offline)
        print('SHA-256 проверен:', name, flush=True)

def verify(pkg, digest):
    path = shell('pm path '+pkg)
    if not path.startswith('package:') or not path.endswith('/base.apk') or '\n' in path:
        raise RuntimeError('Не найден единственный установленный APK '+pkg)
    import shlex
    if shell('sha256sum '+shlex.quote(path[8:])).split()[0] != digest:
        raise RuntimeError('Другая версия APK. Останавливаюсь без замены '+pkg)
    shell('run-as '+pkg+' id')

def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument('--download', action='store_true', help='Скачать и проверить файлы без ADB')
    modes.add_argument('--offline', action='store_true', help='Использовать только локальные файлы')
    parser.add_argument('--phone', action='store_true', help='Подключить ADB через Termux')
    args = parser.parse_args(argv)
    if args.download:
        prepare(False)
        print('Файлы готовы. Подключись к Wi-Fi и выполни python', Path(sys.argv[0]).name, '--phone --offline')
        return
    if args.offline:
        prepare(True)
    if not ADB:
        raise RuntimeError('Не найден adb. В Termux выполни pkg install android-tools.')
    if args.phone:
        connect_phone()
    if adb('get-state') != 'device' or shell('am get-current-user') != '0':
        raise RuntimeError('Проверь подключение ADB в основном профиле телефона.')
    verify(OLD,SRC)
    if 'package:'+NEW not in shell('pm list packages '+NEW).splitlines():
        name, digest = assets()[0]
        fetch(name, digest, offline=args.offline)
        print('Устанавливаю iDroid Pixel рядом с iDroid. Не открывай приложения до конца переноса.',flush=True)
        result=adb('install','--no-incremental',str(HERE / name))
        print(result)
        if 'Success' not in result:
            raise RuntimeError('Install failed')
    verify(NEW,APK)
    print('Оба APK проверены. Проверяю данные iOS.',flush=True)
    shell('run-as '+OLD+' sh -c "test -s files/root/sbin/launchd && test -s files/disks/disk0s1"')
    shell('run-as '+NEW+' sh -c "test ! -e files/root && test ! -e files/disks && test ! -e files/device"')
    worker = fetch(*assets()[1], offline=args.offline)
    print('Перед переносом сохрани работу в iOS.')
    if input('Остановить оба приложения и скопировать iOS на телефоне? [y/N] ').strip().lower()!='y':
        return
    for pkg in (OLD,NEW):
        shell('am force-stop '+pkg)
    sizes = shell('run-as '+OLD+' du -sk files/root files/disks').splitlines()
    need = sum(int(line.split()[0]) for line in sizes)
    free=int(shell('df -k /data').splitlines()[-1].split()[3])
    print('Свободно МиБ:', free//1024, 'iOS МиБ:', need//1024)
    if free < need+3*1024*1024:
        raise RuntimeError('Недостаточно места для второй копии iOS.')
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
        print('Копирую данные на телефоне. Не закрывай терминал и не отключай отладку.',flush=True)
        send="run-as "+OLD+" sh -c 'cd files && ../"+name+" send'"
        receive="run-as "+NEW+" sh -c 'mkdir -p files && cd files && ../"+name+" receive'"
        result=shell(send+' | '+receive)
        if 'PIXEL_IMPORT_OK' not in result:
            raise RuntimeError(result)
        print('Готово. Теперь можно открыть iDroid Pixel. Старая установка и её данные сохранены.')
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
        print('Остановлено:',e,file=sys.stderr)
        sys.exit(1)
    finally:
        if serial:
            subprocess.run([ADB, 'disconnect', serial], check=False)
            print('Отключи беспроводную отладку. В её настройках можно удалить сопряжение Termux.')
