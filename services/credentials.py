"""Pinned JWT verification and Lattice-compatible encrypted JSON requests."""

import base64
import json
import os
import re
from pathlib import Path
from time import time

from dependencies.exception import ExceptionDependency
from exceptions import app
from services.abstraction import IService
from services.accounts import SESSION_SECONDS, digest


class CredentialsPolicy(IService):
    public_key = None
    private_key = None

    @IService.step(__name__, "identity.configure")
    def __init__(self):
        issuer = os.getenv("WAREHOUSE_JWT_ISSUER")
        audience = os.getenv("WAREHOUSE_JWT_AUDIENCE")
        pem = os.getenv("WAREHOUSE_JWT_PUBLIC_KEY")
        if any(v is not None for v in (issuer, audience, pem)):
            from cryptography.hazmat.primitives.asymmetric.rsa import RSAPublicKey
            from cryptography.hazmat.primitives.serialization import load_pem_public_key

            if not (issuer and audience and pem):
                raise ValueError("JWT requires issuer, audience and public key")
            self.public_key = load_pem_public_key(Path(pem).read_bytes())
            if not isinstance(self.public_key, RSAPublicKey) or self.public_key.key_size < 2048:
                raise ValueError("Expected RSA public key of at least 2048 bits")
            self.issuer, self.audience = issuer, audience
        path = os.getenv("WAREHOUSE_ECDH_KEY")
        if path is not None:
            from cryptography.hazmat.primitives.asymmetric import ec
            from cryptography.hazmat.primitives.serialization import (
                load_pem_private_key,
            )

            self.private_key = load_pem_private_key(Path(path).read_bytes(), password=None)
            if not isinstance(self.private_key, ec.EllipticCurvePrivateKey) or not isinstance(
                self.private_key.curve, ec.SECP256R1
            ):
                raise ValueError("Expected P-256 private key")

    @IService.step(__name__, "identity.jwt")
    def identify(self, token, repository):
        import jwt

        try:
            claims = jwt.decode(
                token,
                self.public_key,
                algorithms=["RS256"],
                issuer=self.issuer,
                audience=self.audience,
                options={"require": ["iss", "aud", "iat", "exp", "sub", "jti", "token_use"]},
            )
            if (
                claims["token_use"] != "access"
                or not claims["jti"]
                or not re.fullmatch(r"[a-z0-9][a-z0-9_.-]{2,63}", claims["sub"])
                or type(claims["iat"]) is not int
                or type(claims["exp"]) is not int
                or not 0 < claims["exp"] - claims["iat"] <= SESSION_SECONDS
            ):
                return None
        except (jwt.PyJWTError, ValueError, TypeError, OverflowError, RecursionError):
            return None
        key = digest(json.dumps([self.issuer, claims["jti"]]).encode())
        if repository.revoked(key, time()):
            return None
        # External tokens never grant write access to the warehouse.
        return repository.principal(claims["sub"], "reader", key, claims["exp"])

    @IService.step(__name__, "request.decrypt")
    def decrypt(self, raw, headers):
        from cryptography.exceptions import InvalidTag, UnsupportedAlgorithm
        from cryptography.hazmat.primitives import hashes, serialization
        from cryptography.hazmat.primitives.asymmetric import ec
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM
        from cryptography.hazmat.primitives.kdf.hkdf import HKDF

        def decode(value):
            return base64.b64decode(value, validate=True)

        try:
            body = json.loads(raw)
            if (
                not isinstance(body, dict)
                or body.get("encrypted") is not True
                or body.get("algorithm") != "AES-GCM"
            ):
                raise ValueError
            keys = headers.getlist("x-client-public-key")
            if "client_public_key" in body:
                keys.append(body["client_public_key"])
            if len(keys) != 1:
                raise ValueError
            peer = serialization.load_der_public_key(decode(keys[0]))
            if not isinstance(peer, ec.EllipticCurvePublicKey) or not isinstance(
                peer.curve, ec.SECP256R1
            ):
                raise ValueError
            iv = decode(body["iv"])
            if len(iv) != 12:
                raise ValueError
            shared = self.private_key.exchange(ec.ECDH(), peer)
            key = HKDF(hashes.SHA256(), 32, b"lattice-ecdh-salt", b"lattice-ecdh").derive(shared)
            plaintext = AESGCM(key).decrypt(iv, decode(body["payload"]), None)
            if not isinstance(json.loads(plaintext), dict):
                raise ValueError
            return plaintext
        except (InvalidTag, UnsupportedAlgorithm, KeyError, TypeError, ValueError, RecursionError):
            raise ExceptionDependency.create(app.InvalidEnvelope) from None
