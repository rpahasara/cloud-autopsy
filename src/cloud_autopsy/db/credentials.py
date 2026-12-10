"""Secure credential-file loading (CA-MS-04 P5, CRED-02, AT-29). POSIX only; synthetic credentials only.

``read_secret(directory, name)`` reads one credential file and checks **the objects actually opened**, not
the paths, so a file swapped between a check and the read cannot pass (no check-then-open race):

1. the directory is opened with ``O_DIRECTORY | O_NOFOLLOW``; its ``fstat`` must show a directory owned by
   the effective user with no group or other permission bits (``mode & 0o077 == 0``);
2. the file is opened relative to that directory descriptor with ``O_NOFOLLOW | O_NONBLOCK``, so a symbolic
   link in the last component is refused (``ELOOP``) and a FIFO cannot block the reader;
3. its ``fstat`` must show a regular file owned by the effective user, with no group or other permission
   bits, exactly one hard link and at most ``max_bytes`` bytes;
4. the content must be non-empty printable ASCII without spaces (one trailing newline is allowed).

Each refusal raises ``CredentialError`` whose ``check`` names the failing check; the message never contains
the credential or the file's content. Limits: ``O_NOFOLLOW`` covers the last component of each path only, so
symbolic links in the directory's parent path are followed (the parent path is deployment configuration);
ownership is checked against the effective user, so a deployment that wants role separation must run each
process role under its own OS user (otherwise every role's process can open every role's directory).
"""

import errno
import os
import stat

MAX_SECRET_BYTES = 4096
NAME_CHARS = frozenset("abcdefghijklmnopqrstuvwxyz0123456789_.-")


class CredentialError(RuntimeError):
    """A credential file failed a check. ``check`` names it; the message never holds secret material."""

    def __init__(self, check, message):
        self.check = check
        super().__init__(f"{check}: {message}")


def _private(st, kind, expected_uid):
    if st.st_uid != expected_uid:
        raise CredentialError(f"{kind}_owner", f"the credential {kind} is not owned by the effective user")
    if st.st_mode & 0o077:
        raise CredentialError(f"{kind}_permissions",
                              f"the credential {kind} grants group or other access (mode {stat.S_IMODE(st.st_mode):o})")


def read_secret(directory, name, *, max_bytes=MAX_SECRET_BYTES, expected_uid=None):
    """The credential in ``directory/name``, after every check above; raises ``CredentialError``."""
    if os.name != "posix" or not hasattr(os, "O_NOFOLLOW"):
        raise CredentialError("platform", "secure credential loading requires POSIX")
    if not name or name.startswith(".") or not set(name) <= NAME_CHARS:
        raise CredentialError("name", "credential file names are plain lowercase file names")
    uid = os.geteuid() if expected_uid is None else expected_uid
    try:
        dfd = os.open(directory, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC)
    except OSError as exc:
        # With O_DIRECTORY | O_NOFOLLOW, Linux reports a symbolic link as ENOTDIR (other systems: ELOOP).
        if exc.errno == errno.ELOOP or (exc.errno == errno.ENOTDIR and os.path.islink(directory)):
            raise CredentialError("directory_symlink", "the credential directory is a symbolic link") from None
        if exc.errno == errno.ENOTDIR:
            raise CredentialError("directory_not_directory", "the credential directory is not a directory") from None
        raise CredentialError("directory_missing", "the credential directory cannot be opened") from None
    try:
        dst = os.fstat(dfd)
        if not stat.S_ISDIR(dst.st_mode):
            raise CredentialError("directory_not_directory", "the credential directory is not a directory")
        _private(dst, "directory", uid)
        try:
            fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC, dir_fd=dfd)
        except OSError as exc:
            if exc.errno == errno.ELOOP:
                raise CredentialError("file_symlink", "the credential file is a symbolic link") from None
            if exc.errno == errno.ENOENT:
                raise CredentialError("file_missing", "the credential file does not exist") from None
            raise CredentialError("file_unreadable", "the credential file cannot be opened") from None
        try:
            st = os.fstat(fd)
            if not stat.S_ISREG(st.st_mode):
                raise CredentialError("file_not_regular", "the credential file is not a regular file")
            _private(st, "file", uid)
            if st.st_nlink != 1:
                raise CredentialError("file_hard_links", "the credential file has more than one hard link")
            if st.st_size > max_bytes:
                raise CredentialError("file_too_large", f"the credential file exceeds {max_bytes} bytes")
            data = b""
            while len(data) <= max_bytes:
                chunk = os.read(fd, max_bytes + 1 - len(data))
                if not chunk:
                    break
                data += chunk
            if len(data) > max_bytes:
                raise CredentialError("file_too_large", f"the credential file exceeds {max_bytes} bytes")
        finally:
            os.close(fd)
    finally:
        os.close(dfd)
    if data.endswith(b"\n"):
        data = data[:-1]
    if not data or not all(0x21 <= b <= 0x7E for b in data):
        raise CredentialError("content_invalid", "the credential is empty or not printable ASCII without spaces")
    return data.decode("ascii")
