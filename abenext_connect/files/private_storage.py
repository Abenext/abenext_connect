"""Immutable, private Linux site storage; no public URLs or user paths.

Store only validated original bytes under customer/company/draft identities.
Directory descriptors and O_NOFOLLOW reject symlink traversal. Atomic
no-replace publication preserves prior bytes, including on failed DB commits.
No automatic deletion or unverified fallback.
"""
from contextlib import contextmanager
import hashlib
import os
import re
import secrets
import stat

from .integrity import MAX_BYTES

ROOT="abenext-connect-originals"
QUARANTINE_ROOT="abenext-connect-quarantine"
MIN_FREE_BYTES=128*1024*1024


def identity(value):
    if not isinstance(value,str) or not re.fullmatch(r"[a-f0-9]{64}",value):
        raise ValueError("Invalid storage identity")
    return value


def validate_limits(max_documents,max_mib):
    if type(max_documents) is not int or not 1<=max_documents<=10000:
        raise ValueError("Document quota must be 1–10000")
    if type(max_mib) is not int or not 1<=max_mib<=50000:
        raise ValueError("Storage quota must be 1–50000 MiB")
    return max_documents,max_mib


def check_quota(count,used,size,max_documents,max_mib):
    validate_limits(max_documents,max_mib)
    if min(count,used,size)<0 or size==0 or count+1>max_documents or used+size>max_mib*1024*1024:
        raise ValueError("Customer document storage quota exceeded")


def _flags():
    return os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW|os.O_CLOEXEC


@contextmanager
def _directory(private_dir,customer,company,create=False,*,root=ROOT):
    # Site private directory is supplied by trusted server configuration.
    # Its parents must be owned and protected by the site operator.
    if root not in (ROOT,QUARANTINE_ROOT):raise ValueError("Invalid private storage root")
    parts=(root,identity(customer),identity(company))
    fd=os.open(private_dir,_flags())
    try:
        for part in parts:
            if create:
                try:
                    os.mkdir(part,mode=0o700,dir_fd=fd)
                    os.fsync(fd)
                except FileExistsError:
                    pass
            new=os.open(part,_flags(),dir_fd=fd)
            try:
                info=os.fstat(new)
                if info.st_uid!=os.geteuid() or info.st_mode&0o077:
                    raise ValueError("Private storage directory permissions are unsafe")
            except BaseException:
                os.close(new)
                raise
            os.close(fd)
            fd=new
        yield fd
    finally:
        os.close(fd)


def _validate_bytes(raw,size,digest):
    identity(digest)
    if type(size) is not int or not 0<size<=MAX_BYTES:
        raise ValueError("Invalid original size")
    if not isinstance(raw,bytes) or len(raw)!=size or hashlib.sha256(raw).hexdigest()!=digest:
        raise ValueError("Original checksum or size differs")
    return raw


def _read(fd,name,size,digest):
    identity(digest)
    if type(size) is not int or not 0<size<=MAX_BYTES:
        raise ValueError("Invalid original size")
    handle=os.open(name,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK|os.O_CLOEXEC,dir_fd=fd)
    with os.fdopen(handle,"rb") as stream:
        info=os.fstat(stream.fileno())
        if (not stat.S_ISREG(info.st_mode) or info.st_uid!=os.geteuid()
                or info.st_mode&0o077 or info.st_size!=size):
            raise ValueError("Unsafe private original or size mismatch")
        return _validate_bytes(stream.read(size+1),size,digest)


def read(private_dir,customer,company,draft,size,digest,*,root=ROOT):
    name=identity(draft)+".bin"
    with _directory(private_dir,customer,company,root=root) as fd:
        return _read(fd,name,size,digest)


def store(private_dir,customer,company,draft,raw,digest,*,root=ROOT):
    _validate_bytes(raw,len(raw),digest)
    name=identity(draft)+".bin"
    with _directory(private_dir,customer,company,create=True,root=root) as fd:
        try:
            _read(fd,name,len(raw),digest)
            return
        except FileNotFoundError:
            pass
        space=os.fstatvfs(fd)
        if space.f_bavail*space.f_frsize<len(raw)+MIN_FREE_BYTES:
            raise ValueError("Private storage free-space reserve reached")
        tmp=".pending-"+secrets.token_hex(24)
        handle=os.open(tmp,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW|os.O_CLOEXEC,0o600,dir_fd=fd)
        try:
            with os.fdopen(handle,"wb") as stream:
                stream.write(raw)
                stream.flush()
                os.fsync(stream.fileno())
            try:
                os.link(tmp,name,src_dir_fd=fd,dst_dir_fd=fd,follow_symlinks=False)
                os.fsync(fd)
            except FileExistsError:
                # Concurrent identical write is idempotent; never overwrite.
                pass
            _read(fd,name,len(raw),digest)
        finally:
            os.unlink(tmp,dir_fd=fd)
            os.fsync(fd)


def clear_quarantine(private_dir,customer,company,intake,size,digest):
    """Delete only verified quarantine bytes, never approved originals."""
    name=identity(intake)+".bin"
    with _directory(private_dir,customer,company,root=QUARANTINE_ROOT) as fd:
        _read(fd,name,size,digest)
        os.unlink(name,dir_fd=fd)
        os.fsync(fd)
