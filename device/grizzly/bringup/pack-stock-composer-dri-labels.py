#!/usr/bin/env python3
"""Add two labeled D1 DRM character inodes to the private RAM payload.

No stock bytes or built image may be committed. This checks an exact input
archive and performs no phone operation.
"""

import argparse
import hashlib
import os
from pathlib import Path
import shutil
import stat
import subprocess
import tarfile
from tempfile import TemporaryDirectory

INPUT_SIZE = 130996629
INPUT_SHA = '8fc743a857b6c4b8e994aee430622a84d58674a154b5c7c3f14a1d49ab885031'
IMAGES = {
    'product.erofs': 'bd8d0eef88e50ceaccce0cb9e6e3743d323f28fa26ee2eb6d970614b6fdde76f',
    'system.erofs': 'c6f0ae1618c8a2e17bcaff2a13bb6f75a300c2e24cc685717c84de19469b5bb2',
    'system_ext.erofs': '91b38410e2f0fb543f15ce0d38341201fe870832f2575b954e58afedeab01c10',
    'vendor.erofs': '05cbd55bced6ca430c9970abe0eaa8820f6047223080ef8c388c83a5d9b1a720',
    'outer_labels.erofs': '7dcb042402fa70e3f2e9b22c9fb403b753c54e049f74907561ad4a951dc600d0',
}
NODES = (
    ('dri/card0', 226, 0, 'u:object_r:graphics_device:s0'),
    ('dri/renderD128', 226, 128, 'u:object_r:gpu_device:s0'),
)

def sha(path):
    with Path(path).open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()

def run(*args, **kwargs):
    return subprocess.run([str(x) for x in args], check=True, **kwargs)

def main():
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('base_archive', type=Path)
    parser.add_argument('output', type=Path)
    parser.add_argument('--mkfs', type=Path, required=True)
    parser.add_argument('--fsck', type=Path, required=True)
    parser.add_argument('--dump', type=Path, required=True)
    args = parser.parse_args()
    base = args.base_archive
    output = args.output.resolve()
    if output.is_relative_to(Path(__file__).resolve().parents[3]):
        parser.error('private payload must stay outside the repository')
    output.parent.mkdir(parents=True, exist_ok=True)
    if output.exists():
        raise ValueError('refusing to overwrite payload')
    if base.stat().st_size != INPUT_SIZE or sha(base) != INPUT_SHA:
        raise ValueError('pinned restricted Composer payload differs')
    with TemporaryDirectory(prefix='grizzly-dri-labels-', dir=output.parent) as temp:
        work = Path(temp)
        raw = work / 'base.tar'
        with raw.open('xb') as dest:
            run('zstd', '-q', '-d', '-c', base, stdout=dest)
        images = work / 'images'
        images.mkdir()
        with tarfile.open(raw) as stream:
            members = stream.getmembers()
            if [m.name for m in members] != list(IMAGES) or not all(m.isfile() for m in members):
                raise ValueError('unexpected payload inventory')
            for m in members:
                path = images / m.name
                with stream.extractfile(m) as source, path.open('xb') as dest:
                    shutil.copyfileobj(source, dest)
                if sha(path) != IMAGES[m.name]:
                    raise ValueError(f'partition hash differs: {m.name}')
        oldroot = work / 'oldroot'
        oldroot.mkdir()
        run(args.fsck, f'--extract={oldroot}', '--xattrs', images / 'outer_labels.erofs',
            stdout=subprocess.DEVNULL)
        files = sorted(p for p in oldroot.rglob('*') if p.is_file())
        if len(files) != 32 or any(p.is_symlink() for p in oldroot.rglob('*')):
            raise ValueError('outer-label file inventory differs')
        original = {str(p.relative_to(oldroot)): sha(p) for p in files}
        source_tar = work / 'source.tar'
        with tarfile.open(source_tar, 'w', format=tarfile.PAX_FORMAT) as stream:
            for path in files:
                name = str(path.relative_to(oldroot))
                label = subprocess.check_output(
                    ['xattr', '-p', 'security.selinux', str(path)], text=True).strip()
                if label not in ('u:object_r:system_lib_file:s0',
                                 'u:object_r:system_linker_config_file:s0',
                                 'u:object_r:linkerconfig_file:s0'):
                    raise ValueError(f'unexpected input label: {name}')
                entry = tarfile.TarInfo(name)
                entry.size = path.stat().st_size
                entry.mode = stat.S_IMODE(path.stat().st_mode)
                entry.uid = entry.gid = entry.mtime = 0
                entry.pax_headers = {'SCHILY.xattr.security.selinux': label}
                with path.open('rb') as source:
                    stream.addfile(entry, source)
            for name, major, minor, label in NODES:
                entry = tarfile.TarInfo(name)
                entry.type = tarfile.CHRTYPE
                entry.mode = 0o666
                entry.uid = entry.gid = entry.mtime = 0
                entry.devmajor, entry.devminor = major, minor
                entry.pax_headers = {'SCHILY.xattr.security.selinux': label}
                stream.addfile(entry)
        new_image = work / 'outer-labels-v51.erofs'
        run(args.mkfs, '-b4096', '--tar=f', '--mount-point=/.outer-labels',
            '--force-uid=0', '--force-gid=0', '--workers=1', '--all-time', '-T', '0',
            '-U', '78922c9c-9622-5d10-8701-6a50ad08de51', new_image, source_tar,
            stdout=subprocess.DEVNULL)
        run(args.fsck, new_image, stdout=subprocess.DEVNULL)
        checked = work / 'checked'
        checked.mkdir()
        run(args.fsck, f'--extract={checked}', new_image, stdout=subprocess.DEVNULL)
        if {str(p.relative_to(checked)): sha(p) for p in checked.rglob('*') if p.is_file()} != original:
            raise ValueError('existing 32 outer files changed')
        for name, _, _, _ in NODES:
            details = subprocess.check_output(
                [str(args.dump), '--path=/' + name, str(new_image)], text=True)
            if 'char dev' not in details or 'Xattr size: 0' in details:
                raise ValueError(f'character inode missing: {name}')
        shutil.copy2(new_image, images / 'outer_labels.erofs')
        out_tar = work / 'output.tar'
        with tarfile.open(out_tar, 'w', format=tarfile.USTAR_FORMAT) as stream:
            for name in IMAGES:
                path = images / name
                entry = tarfile.TarInfo(name)
                entry.size = path.stat().st_size
                entry.mode = 0o644
                entry.uid = entry.gid = entry.mtime = 0
                with path.open('rb') as source:
                    stream.addfile(entry, source)
        with output.open('xb') as dest:
            run('zstd', '-q', '-3', '-c', out_tar, stdout=dest)
        if output.stat().st_size > 150_000_000:
            output.unlink()
            raise ValueError('receiver size limit exceeded')
        checked_tar = work / 'checked-output.tar'
        with checked_tar.open('xb') as dest:
            run('zstd', '-q', '-d', '-c', output, stdout=dest)
        with tarfile.open(checked_tar) as stream:
            members = stream.getmembers()
            if [m.name for m in members] != list(IMAGES):
                output.unlink()
                raise ValueError('repacked payload inventory differs')
            for member in members:
                with stream.extractfile(member) as source:
                    if hashlib.file_digest(source, 'sha256').hexdigest() != sha(images / member.name):
                        output.unlink()
                        raise ValueError(f'repacked image differs: {member.name}')
        print(f'payload={output.stat().st_size} sha256={sha(output)}')
        print(f'outer_labels.erofs={new_image.stat().st_size} sha256={sha(new_image)}')

if __name__ == '__main__':
    main()
