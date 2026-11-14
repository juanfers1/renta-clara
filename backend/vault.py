"""macOS encrypted store and offline backup operations."""
import argparse
import fcntl
import getpass
import hashlib
import os
import plistlib
import shutil
import subprocess
import sys
import tempfile
import warnings
from contextlib import contextmanager
from pathlib import Path

HDIUTIL = "/usr/bin/hdiutil"


def hdiutil(*args, secret=None):
    try:
        return subprocess.run([HDIUTIL, *map(str, args)], input=secret, capture_output=True,
                              check=True, timeout=90).stdout
    except (OSError, subprocess.SubprocessError):
        raise ValueError("macOS no pudo completar la operación del volumen. Comprueba su estado y la contraseña.") from None


def attached_images():
    return plistlib.loads(hdiutil("info", "-plist"))["images"]


def is_encrypted(image):
    return plistlib.loads(hdiutil("isencrypted", "-plist", image)).get("encrypted") is True


def require_locked(image):
    if any(Path(item["image-path"]).resolve() == image for item in attached_images()):
        raise ValueError("Primero detén el servidor y desmonta el volumen.")


def mounted_store(image, mount):
    image = image.resolve(strict=True)
    mount = mount.resolve(strict=True)
    if not mount.is_mount():
        raise ValueError("El almacén requiere un volumen cifrado montado.")
    for item in attached_images():
        if Path(item["image-path"]).resolve() != image or not item.get("image-encrypted"):
            continue
        if any(Path(entity["mount-point"]).resolve() == mount for entity in item["system-entities"] if "mount-point" in entity):
            root = mount / "expedientes"
            if root.is_symlink() or (root.exists() and root.stat().st_dev != mount.stat().st_dev):
                raise ValueError("El directorio de expedientes está fuera del volumen cifrado.")
            for directory, dirs, files in os.walk(root):
                for name in (*dirs, *files):
                    entry = Path(directory) / name
                    if entry.is_symlink() or entry.stat().st_dev != mount.stat().st_dev:
                        raise ValueError("El almacén contiene una referencia fuera del volumen cifrado.")
            return root
    raise ValueError("El punto de montaje no corresponde a la imagen cifrada indicada.")


def create(image, secret, size="2g"):
    if image.exists() or image.is_symlink() or image.suffix != ".sparseimage":
        raise ValueError("Indica un archivo .sparseimage nuevo.")
    hdiutil("create", "-size", size, "-type", "SPARSE", "-fs", "APFS",
            "-volname", "Renta Clara", "-encryption", "AES-256", "-stdinpass", image, secret=secret)
    image.chmod(0o600)
    if not is_encrypted(image):
        raise ValueError("macOS no confirmó el cifrado de la imagen.")


@contextmanager
def image_lock(image):
    image = image.resolve(strict=True)
    lock = image.with_name(image.name + ".lock")
    fd = os.open(lock, os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
    try:
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise ValueError("El volumen está en uso. Detén el servidor antes de administrarlo.") from None
        yield
    finally:
        os.close(fd)


@contextmanager
def mounted_lock(mount):
    fd = os.open(mount, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        if not mount.is_mount():
            raise ValueError("El volumen debe estar montado.")
        yield
    finally:
        os.close(fd)


def attach(image, mount, secret):
    with image_lock(image):
        require_locked(image)
        if mount.exists() or mount.is_symlink():
            raise ValueError("Usa una ruta de montaje nueva. macOS crea el directorio al abrir el volumen.")
        if not is_encrypted(image):
            raise ValueError("Usa una imagen cifrada.")
        hdiutil("attach", "-mountpoint", mount, "-nobrowse", "-owners", "on", "-stdinpass", image, secret=secret)
        try:
            return mounted_store(image, mount)
        except Exception:
            hdiutil("detach", mount)
            raise


def detach(image, mount):
    with image_lock(image):
        mounted_store(image, mount)
        hdiutil("detach", mount)


def file_digest(path):
    with path.open("rb") as source:
        return hashlib.file_digest(source, "sha256").hexdigest()


def copy_locked(image, destination):
    """Copy an unmounted encrypted image and publish only after verifying its bytes."""
    with image_lock(image):
        require_locked(image)
        if not is_encrypted(image) or destination.exists() or destination.is_symlink():
            raise ValueError("Usa una imagen cifrada cerrada y un destino nuevo.")
        with tempfile.NamedTemporaryFile(dir=destination.parent, prefix=".rc-copia-") as staging:
            with image.open("rb") as source:
                shutil.copyfileobj(source, staging)
            staging.flush()
            os.fsync(staging.fileno())
            if file_digest(image) != file_digest(Path(staging.name)):
                raise ValueError("La copia no coincide con la imagen de origen.")
            os.link(staging.name, destination)


def password(confirm=False):
    if not sys.stdin.isatty():
        raise ValueError("Ejecuta este comando desde Terminal para introducir la contraseña del volumen.")
    with warnings.catch_warnings():
        warnings.simplefilter("error", getpass.GetPassWarning)
        value = getpass.getpass("Contraseña del volumen: ")
        if confirm and (len(value) < 20 or value != getpass.getpass("Repite la contraseña: ")):
            raise ValueError("Usa una contraseña de al menos 20 caracteres y repítela exactamente.")
    if "\0" in value:
        raise ValueError("Contraseña no válida.")
    return value.encode() + b"\0"


def reset_account(image, mount, email, value):
    from server import password_hash
    from store import Store
    import secrets

    if not 12 <= len(value) <= 128:
        raise ValueError("Usa una contraseña de 12 a 128 caracteres.")
    with image_lock(image), mounted_lock(mount):
        root = mounted_store(image, mount)
        if not (root / "data.sqlite").is_file():
            raise ValueError("No hay una base de cuentas en el volumen.")
        store = Store(root)
        with store.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            user = db.execute("SELECT id FROM users WHERE email=?", (email.strip().lower(),)).fetchone()
            if not user:
                raise ValueError("La cuenta indicada no existe.")
            salt = secrets.token_hex(16)
            db.execute("UPDATE users SET salt=?,password=? WHERE id=?", (salt, password_hash(value, salt), user["id"]))
            db.execute("DELETE FROM sessions WHERE user_id=?", (user["id"],))
            db.execute("DELETE FROM resets WHERE user_id=?", (user["id"],))
            store.audit(db, user["id"], "clave_restablecida_localmente", user["id"])


def main():
    parser = argparse.ArgumentParser(description="Volumen cifrado local de Renta Clara")
    parser.add_argument("action", choices=["crear", "abrir", "cerrar", "copiar", "restaurar", "recuperar-cuenta"])
    parser.add_argument("image", type=Path)
    parser.add_argument("destination", type=Path, nargs="?")
    args = parser.parse_args()
    if sys.platform != "darwin":
        parser.error("Este comando requiere macOS.")
    if (args.action == "crear") == bool(args.destination):
        parser.error("Indica solo la imagen para crearla y añade el destino para las otras operaciones.")
    os.umask(0o077)
    image = args.image.expanduser().resolve()
    destination = args.destination.expanduser().resolve() if args.destination else None
    try:
        if args.action == "crear":
            create(image, password(confirm=True))
        elif args.action == "abrir":
            print(attach(image, destination, password()))
        elif args.action == "cerrar":
            detach(image, destination)
        elif args.action == "recuperar-cuenta":
            if not sys.stdin.isatty():
                raise ValueError("Ejecuta la recuperación desde Terminal.")
            email = input("Correo de la cuenta: ")
            with warnings.catch_warnings():
                warnings.simplefilter("error", getpass.GetPassWarning)
                value = getpass.getpass("Nueva contraseña de la cuenta: ")
                if value != getpass.getpass("Repite la contraseña: "):
                    raise ValueError("Las contraseñas deben coincidir.")
            reset_account(image, destination, email, value)
        else:
            copy_locked(image, destination)
        print("Operación completada.")
    except (ValueError, OSError, getpass.GetPassWarning) as error:
        parser.exit(1, f"{error}\n")


if __name__ == "__main__":
    main()
