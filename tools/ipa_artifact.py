"""Encrypt the IPA on the runner. The recipient private key stays off GitHub."""
import argparse
import hashlib
from pathlib import Path
from nacl.public import PrivateKey, PublicKey, SealedBox


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--recipient", help="32-byte recipient public key in hex")
    mode.add_argument("--private-key", type=Path, help="Local recipient private key file")
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    data = args.source.read_bytes()
    if args.recipient:
        result = SealedBox(PublicKey(bytes.fromhex(args.recipient))).encrypt(data)
    else:
        result = SealedBox(PrivateKey(args.private_key.read_bytes())).decrypt(data)
    with args.output.open("xb") as dest:
        dest.write(result)
    print("Output SHA-256", hashlib.sha256(result).hexdigest())


if __name__ == "__main__":
    main()
