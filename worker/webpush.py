import base64
import ctypes
import ctypes.util
import hashlib
import hmac
import json
import os
import struct
import subprocess
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

from config import VAPID_PATH, atomic_write_json

# ASN.1 SubjectPublicKeyInfo prefix for uncompressed NIST P-256 public key (65 bytes follow)
P256_SPKI_PREFIX = bytes.fromhex("3059301306072a8648ce3d020106082a8648ce3d030107034200")
EVP_CTRL_GCM_SET_IVLEN = 0x9
EVP_CTRL_GCM_GET_TAG = 0x10

_LIBCRYPTO = None


def _get_libcrypto():
    global _LIBCRYPTO
    if _LIBCRYPTO is not None:
        return _LIBCRYPTO
    candidates = [
        ctypes.util.find_library("crypto"),
        "/data/data/com.termux/files/usr/lib/libcrypto.so.3",
        "/data/data/com.termux/files/usr/lib/libcrypto.so",
        "/opt/homebrew/opt/openssl@3/lib/libcrypto.3.dylib",
        "/usr/local/opt/openssl@3/lib/libcrypto.3.dylib",
    ]
    lib = None
    for path in candidates:
        if not path:
            continue
        try:
            lib = ctypes.CDLL(path)
            if hasattr(lib, "EVP_aes_128_gcm"):
                break
        except OSError:
            lib = None
    if lib is None:
        raise RuntimeError("OpenSSL libcrypto를 찾을 수 없습니다.")

    lib.EVP_CIPHER_CTX_new.restype = ctypes.c_void_p
    lib.EVP_CIPHER_CTX_free.argtypes = [ctypes.c_void_p]
    lib.EVP_aes_128_gcm.restype = ctypes.c_void_p
    lib.EVP_EncryptInit_ex.argtypes = [
        ctypes.c_void_p,
        ctypes.c_void_p,
        ctypes.c_void_p,
        ctypes.c_char_p,
        ctypes.c_char_p,
    ]
    lib.EVP_EncryptInit_ex.restype = ctypes.c_int
    lib.EVP_CIPHER_CTX_ctrl.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_int, ctypes.c_void_p]
    lib.EVP_CIPHER_CTX_ctrl.restype = ctypes.c_int
    lib.EVP_EncryptUpdate.argtypes = [
        ctypes.c_void_p,
        ctypes.c_char_p,
        ctypes.POINTER(ctypes.c_int),
        ctypes.c_char_p,
        ctypes.c_int,
    ]
    lib.EVP_EncryptUpdate.restype = ctypes.c_int
    lib.EVP_EncryptFinal_ex.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.POINTER(ctypes.c_int)]
    lib.EVP_EncryptFinal_ex.restype = ctypes.c_int

    _LIBCRYPTO = lib
    return lib


def aes_128_gcm_encrypt(key: bytes, nonce: bytes, plaintext: bytes) -> bytes:
    lib = _get_libcrypto()
    ctx = lib.EVP_CIPHER_CTX_new()
    if not ctx:
        raise RuntimeError("EVP_CIPHER_CTX_new 실패")
    try:
        if lib.EVP_EncryptInit_ex(ctx, lib.EVP_aes_128_gcm(), None, None, None) != 1:
            raise RuntimeError("EVP_EncryptInit_ex (cipher) 실패")
        if lib.EVP_CIPHER_CTX_ctrl(ctx, EVP_CTRL_GCM_SET_IVLEN, len(nonce), None) != 1:
            raise RuntimeError("EVP_CTRL_GCM_SET_IVLEN 실패")
        if lib.EVP_EncryptInit_ex(ctx, None, None, key, nonce) != 1:
            raise RuntimeError("EVP_EncryptInit_ex (key/iv) 실패")

        out_buf = ctypes.create_string_buffer(len(plaintext) + 16)
        out_len = ctypes.c_int(0)
        if lib.EVP_EncryptUpdate(ctx, out_buf, ctypes.byref(out_len), plaintext, len(plaintext)) != 1:
            raise RuntimeError("EVP_EncryptUpdate 실패")

        final_buf = ctypes.create_string_buffer(16)
        final_len = ctypes.c_int(0)
        if lib.EVP_EncryptFinal_ex(ctx, final_buf, ctypes.byref(final_len)) != 1:
            raise RuntimeError("EVP_EncryptFinal_ex 실패")

        tag_buf = ctypes.create_string_buffer(16)
        if lib.EVP_CIPHER_CTX_ctrl(ctx, EVP_CTRL_GCM_GET_TAG, 16, tag_buf) != 1:
            raise RuntimeError("EVP_CTRL_GCM_GET_TAG 실패")

        return out_buf.raw[: out_len.value] + final_buf.raw[: final_len.value] + tag_buf.raw
    finally:
        lib.EVP_CIPHER_CTX_free(ctx)


def b64u_encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def b64u_decode(text: str) -> bytes:
    pad = "=" * ((4 - len(text) % 4) % 4)
    return base64.urlsafe_b64decode(text + pad)


def hkdf_extract(salt: bytes, ikm: bytes) -> bytes:
    return hmac.new(salt, ikm, hashlib.sha256).digest()


def hkdf_expand(prk: bytes, info: bytes, length: int) -> bytes:
    t = b""
    okm = b""
    counter = 1
    while len(okm) < length:
        t = hmac.new(prk, t + info + bytes([counter]), hashlib.sha256).digest()
        okm += t
        counter += 1
    return okm[:length]


def _run_openssl(args, input_bytes=None) -> bytes:
    proc = subprocess.run(
        ["openssl", *args],
        input=input_bytes,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        check=False,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"openssl 실패: {proc.stderr.decode('utf-8', errors='replace').strip()}")
    return proc.stdout


def generate_p256_keypair():
    priv_pem = _run_openssl(["ecparam", "-name", "prime256v1", "-genkey", "-noout"])
    pub_der = _run_openssl(["ec", "-pubout", "-outform", "DER"], input_bytes=priv_pem)
    if len(pub_der) < 65 or pub_der[-65] != 0x04:
        raise RuntimeError("P-256 공개키 DER 형식이 올바르지 않습니다.")
    return priv_pem, pub_der[-65:]


def _der_sig_to_raw_rs(der: bytes) -> bytes:
    if len(der) < 8 or der[0] != 0x30:
        raise RuntimeError("ECDSA DER 서명 형식 오류")
    idx = 2
    if der[1] & 0x80:
        idx += der[1] & 0x7F
    if der[idx] != 0x02:
        raise RuntimeError("ECDSA DER r 태그 오류")
    r_len = der[idx + 1]
    r_bytes = der[idx + 2 : idx + 2 + r_len]
    idx = idx + 2 + r_len
    if der[idx] != 0x02:
        raise RuntimeError("ECDSA DER s 태그 오류")
    s_len = der[idx + 1]
    s_bytes = der[idx + 2 : idx + 2 + s_len]

    r = int.from_bytes(r_bytes, "big").to_bytes(32, "big")
    s = int.from_bytes(s_bytes, "big").to_bytes(32, "big")
    return r + s


def load_or_create_vapid(path: Path = VAPID_PATH):
    if path.is_file():
        data = json.loads(path.read_text(encoding="utf-8"))
        if data.get("privatePem") and data.get("publicKey"):
            return data
    priv_pem, pub_raw = generate_p256_keypair()
    data = {
        "privatePem": priv_pem.decode("ascii"),
        "publicKey": b64u_encode(pub_raw),
    }
    atomic_write_json(path, data, mode=0o600)
    return data


def build_vapid_header(endpoint: str, vapid: dict, subject: str, ttl_sec: int = 43200) -> str:
    parsed = urllib.parse.urlsplit(endpoint)
    aud = f"{parsed.scheme}://{parsed.netloc}"
    header = {"typ": "JWT", "alg": "ES256"}
    payload = {
        "aud": aud,
        "exp": int(time.time()) + ttl_sec,
        "sub": subject,
    }
    signing_input = (
        f"{b64u_encode(json.dumps(header, separators=(',', ':')).encode('ascii'))}."
        f"{b64u_encode(json.dumps(payload, separators=(',', ':')).encode('ascii'))}"
    ).encode("ascii")

    with tempfile.NamedTemporaryFile("wb", delete=False) as kf:
        kf.write(vapid["privatePem"].encode("ascii"))
        key_path = kf.name
    try:
        os.chmod(key_path, 0o600)
        der_sig = _run_openssl(["dgst", "-sha256", "-sign", key_path], input_bytes=signing_input)
    finally:
        try:
            os.unlink(key_path)
        except OSError:
            pass

    raw_sig = _der_sig_to_raw_rs(der_sig)
    jwt_token = f"{signing_input.decode('ascii')}.{b64u_encode(raw_sig)}"
    return f"vapid t={jwt_token}, k={vapid['publicKey']}"


def ecdh_shared_secret(as_priv_pem: bytes, ua_pub_raw: bytes) -> bytes:
    if len(ua_pub_raw) != 65 or ua_pub_raw[0] != 0x04:
        raise ValueError("p256dh 공개키가 올바르지 않습니다.")
    peer_der = P256_SPKI_PREFIX + ua_pub_raw

    with tempfile.NamedTemporaryFile("wb", delete=False) as kf, tempfile.NamedTemporaryFile("wb", delete=False) as pf:
        kf.write(as_priv_pem)
        pf.write(peer_der)
        key_path = kf.name
        peer_path = pf.name
    try:
        os.chmod(key_path, 0o600)
        secret = _run_openssl(
            ["pkeyutl", "-derive", "-inkey", key_path, "-peerkey", peer_path, "-peerform", "DER"]
        )
        return secret.rjust(32, b"\x00")
    finally:
        for p in (key_path, peer_path):
            try:
                os.unlink(p)
            except OSError:
                pass


def encrypt_aes128gcm(
    plaintext: bytes,
    ua_pub_raw: bytes,
    auth_secret: bytes,
    salt: bytes | None = None,
    as_priv_pem: bytes | None = None,
    as_pub_raw: bytes | None = None,
) -> bytes:
    if salt is None:
        salt = os.urandom(16)
    if as_priv_pem is None or as_pub_raw is None:
        as_priv_pem, as_pub_raw = generate_p256_keypair()

    ecdh_secret = ecdh_shared_secret(as_priv_pem, ua_pub_raw)
    prk_key = hkdf_extract(auth_secret, ecdh_secret)
    key_info = b"WebPush: info\x00" + ua_pub_raw + as_pub_raw
    ikm = hkdf_expand(prk_key, key_info, 32)

    prk = hkdf_extract(salt, ikm)
    cek = hkdf_expand(prk, b"Content-Encoding: aes128gcm\x00", 16)
    nonce = hkdf_expand(prk, b"Content-Encoding: nonce\x00", 12)

    padded = plaintext + b"\x02"
    ciphertext = aes_128_gcm_encrypt(cek, nonce, padded)

    header = salt + struct.pack("!I", 4096) + bytes([len(as_pub_raw)]) + as_pub_raw
    return header + ciphertext


class PushGoneError(Exception):
    pass


def send_web_push(subscription: dict, payload_obj: dict, vapid: dict, subject: str = "mailto:admin@gdrpm.local", ttl: int = 300):
    endpoint = subscription.get("endpoint")
    keys = subscription.get("keys") or {}
    if not endpoint or not keys.get("p256dh") or not keys.get("auth"):
        raise ValueError("구독 정보 형식이 올바르지 않습니다.")

    ua_pub = b64u_decode(keys["p256dh"])
    auth_secret = b64u_decode(keys["auth"])
    plaintext = json.dumps(payload_obj, ensure_ascii=False).encode("utf-8")
    body = encrypt_aes128gcm(plaintext, ua_pub, auth_secret)
    auth_header = build_vapid_header(endpoint, vapid, subject)

    req = urllib.request.Request(
        endpoint,
        data=body,
        method="POST",
        headers={
            "Content-Type": "application/octet-stream",
            "Content-Encoding": "aes128gcm",
            "Content-Length": str(len(body)),
            "TTL": str(ttl),
            "Urgency": "high",
            "Authorization": auth_header,
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=12) as resp:
            return resp.status
    except urllib.error.HTTPError as e:
        if e.code in (404, 410):
            raise PushGoneError(f"만료된 구독 (HTTP {e.code})")
        err_body = e.read().decode("utf-8", errors="replace")[:200]
        raise RuntimeError(f"푸시 발송 실패 (HTTP {e.code}): {err_body}")
