"""Optional Linux view of the same private read-only namespace."""
import errno
from functools import wraps
import os
from pathlib import Path
import stat

from mfusepy import FUSE, FuseOSError, Operations

from crucible import MAX_READ


def route(fn):
    @wraps(fn)
    def invoke(self, path, *args):
        if not path.startswith("/") or path.startswith("//"):
            raise FuseOSError(errno.ENOENT)
        try:
            return fn(self, path[1:], *args)
        except FuseOSError:
            raise
        except FileNotFoundError:
            raise FuseOSError(errno.ENOENT) from None
        except NotADirectoryError:
            raise FuseOSError(errno.ENOTDIR) from None
        except IsADirectoryError:
            raise FuseOSError(errno.EISDIR) from None
        except (ValueError, OSError):
            raise FuseOSError(errno.EIO) from None
    return invoke


class Tree(Operations):
    use_ns = True

    def __init__(self, environment):
        self.env = environment

    @route
    def getattr(self, path, fh=None):
        directory, size = self.env.info(path)
        return dict(st_mode=stat.S_IFDIR | 0o500 if directory else stat.S_IFREG | 0o400,
                    st_size=size, st_nlink=2 if directory else 1, st_uid=os.getuid(), st_gid=os.getgid(),
                    st_atime_ns=0, st_mtime_ns=0, st_ctime_ns=0)

    @route
    def access(self, path, mode):
        directory, _ = self.env.info(path)
        if mode & os.W_OK or mode & os.X_OK and not directory:
            raise FuseOSError(errno.EACCES)
        return 0

    @route
    def readdir(self, path, fh):
        return (".", "..", *self.env.entries(path))

    @route
    def open(self, path, flags):
        if flags & (os.O_ACCMODE | os.O_CREAT | os.O_TRUNC | os.O_APPEND):
            raise FuseOSError(errno.EROFS)
        if self.env.info(path)[0]:
            raise FuseOSError(errno.EISDIR)
        return 0

    @route
    def read(self, path, size, offset, fh):
        return self.env.read(path, offset, min(size, MAX_READ))


def mount(environment, directory):
    dest = Path(directory)
    info = dest.lstat()
    if (not stat.S_ISDIR(info.st_mode) or info.st_uid != os.geteuid()
            or info.st_mode & 0o077 or any(dest.iterdir())):
        raise PermissionError("use an empty owner-only mount directory")
    FUSE(Tree(environment), str(dest.resolve()), foreground=True, nothreads=True,
         ro=True, noexec=True, nosuid=True, nodev=True, default_permissions=True,
         fsname="crucible-"+environment.root[:16])
