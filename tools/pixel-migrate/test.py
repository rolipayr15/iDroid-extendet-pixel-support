# SPDX-License-Identifier: GPL-3.0-or-later
import os, subprocess, tempfile
from pathlib import Path

with tempfile.TemporaryDirectory() as d:
    base = Path(d)
    worker = base / "worker"
    subprocess.run(["go","build","-o",worker,"main.go"], check=True)
    src, dst = base/"old", base/"new"
    dst.mkdir()
    (src/"root/sbin").mkdir(parents=True)
    (src/"disks").mkdir()
    file = src/"root/sbin/launchd"
    file.write_bytes(os.urandom(1200000))
    file.chmod(0o755)
    os.setxattr(file, "user.idroid.test", b"test")
    os.link(file, src/"root/hard")
    os.symlink("/System/test",src/"root/absolute")
    size = 128 << 30
    with (src/"disks/disk0s1").open("wb") as disk:
        disk.write(b"start")
        disk.seek(size-3)
        disk.write(b"end")
    inbox = Path("root/private/var/mobile/Media/iDroidInbox")
    (src/inbox).mkdir(parents=True)
    os.mkfifo(src/inbox/".wake")
    os.mkfifo(src/"root/idroid-clip-in")
    (src/inbox/"payload").write_bytes(b"keep")
    (src/"root/.wake").write_bytes(b"ordinary file")
    data = subprocess.check_output([worker,"send"],cwd=src,timeout=10)
    assert len(data)<1500000
    def load(b):
        return subprocess.run([worker,"receive"],cwd=dst,input=b,stderr=subprocess.PIPE)
    assert load(data[:-16]).returncode != 0 and not list(dst.iterdir())
    load(data).check_returncode()
    assert load(data).returncode != 0
    assert not (dst/inbox/".wake").exists() and not (dst/"root/idroid-clip-in").exists()
    assert (src/inbox/".wake").is_fifo()
    assert (dst/inbox/"payload").read_bytes() == b"keep"
    assert (dst/"root/.wake").read_bytes() == b"ordinary file"
    copy=dst/"root/sbin/launchd"
    assert file.read_bytes()==copy.read_bytes() and copy.stat().st_mode==file.stat().st_mode
    assert os.getxattr(copy,"user.idroid.test")==b"test"
    assert os.path.samefile(copy,dst/"root/hard")
    assert os.readlink(dst/"root/absolute")=="/System/test"
    assert (dst/"setup-by-script").exists()
    disk=dst/"disks/disk0s1"
    assert disk.stat().st_size==size and disk.stat().st_blocks<100
    with disk.open("rb") as f:
        assert f.read(5)==b"start"
        f.seek(size-3)
        assert f.read()==b"end"
    print("Transfer, sparse disk, metadata, truncation and overwrite tests passed")
