# Vault on the Linux host

Install the pinned host libraries in `tools/requirements.txt` and use a new,
owner-only directory. A session starts with no keyring. To sign a message
and check it with only a public key, run from the repository root

```sh
ring=$(mktemp -d)
bin/prism --vault "$ring" vault --action=create --key=builder
bin/prism --vault "$ring" vault --action=public --key=builder |
  bin/prism --vault "$ring" vault --action=import --key=release
printf 'artifact' |
  bin/prism --vault "$ring" vault --action=sign --key=builder |
  bin/prism --vault "$ring" vault --action=check --key=release
```

Use `seal` with a recipient public key and `open` with its private key.
In vesh, explicitly grant `vault [@key=vault]` to each such stage. The
grant authorizes all aliases in that directory. Delegate a separate
directory populated with public bundles to a verifier. Confirm the printed
BLAKE3 identity through a trusted channel before accepting a publisher.
Import does not establish trust. Key names cannot be reused.

NVLT v1 signs the header and payload with ML-DSA-65. Sealing uses ML-KEM-768,
HKDF-SHA256 and ChaCha20-Poly1305 with the header and encapsulation as
associated data. Sealing alone does not authenticate a sender. The maximum
message is 64 MiB. Only a complete authenticated message can reach stdout.
Vesper checks the wire format and compares public identities at a fixed
source cost. Provider code handles the cryptographic operations. No machine
code timing guarantee follows from the Vesper grade.

The Linux broker runs once per request with core dumps disabled. A directory
descriptor and a framed pipe carry the grant and input. Private seeds are
**unencrypted on disk** in owner-only files. Use a protected volume and
test material. Processes under the same user and privileged host software
can still read keys. This prototype has no hardware key isolation, reliable
secret erasure, or rollback protection for the directory.
