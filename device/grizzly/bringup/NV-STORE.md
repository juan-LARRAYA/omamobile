<!-- SPDX-License-Identifier: MIT -->
# Grizzly D1 shared modem backups

Follow the [attended trial gates](../BRINGUP-M1.md#before-every-trial).
Keep the store and backups outside the checkout in private directories.
Use absolute physical paths on the same volume and new destinations.
Stop before reboot or staging below 20 GB free. The Grizzly host tools
run from this checkout or the rescue host bundle. The generic release
backup tool does not depend on them.

```sh
nv=device/grizzly/bringup
store="$work/nv-modem-store"
python3 "$nv/stock-nv-store.py" preflight "$work"
```

## First live use

Create the owner-only store directory with mode 0700. After separate
approval and a successful guarded rescue connection, use the private
reader socket. Request a full standalone backup alongside the compact
one even if offline tests have already populated the store.

```sh
python3 "$nv/stock-nv-transport.py" backup "$trial/nv-backup" \
    --store "$store" --standalone "$trial/nv-standalone"
python3 "$nv/stock-nv-store.py" verify "$trial/nv-standalone"
python3 "$nv/stock-nv-store.py" verify "$trial/nv-backup" --store "$store"
cmp "$trial/nv-standalone/SHA256SUMS" "$trial/nv-backup/SHA256SUMS"
```

This reads all nine partitions in full and checks each against its
own phone digest. The client verifies the standalone copy before
building the compact backup from those same bytes. Failure at any
step stops staging. An offline reconstruction from the store cannot
substitute for this fresh standalone capture.

Keep the standalone backup. Obtain the owner's approval before copying
anything to another disk. Keep full copies of both modem images and
their checksums on a separate private physical disk. Verify the copied
bytes there against the original phone digests. Repeat for new modem
contents. Until that protection is in place, keep using standalone
mode alongside the compact backup. Never include the store or these
recovery copies in routine cleanup.

## Subsequent captures

Once the separate copy is verified, the same backup command can omit
`--standalone`. Read all seven smaller partitions in full on every
rescue. Request fresh phone SHA-256 digests for all nine, including
both modem slots even when their bytes match. A missing or malformed
digest, checksum mismatch, failed guard or interrupted capture stops
the trial. Matching host reads cannot replace a phone digest.

A cache hit requires a verified local image. On a miss the client
writes a private temporary file in the digest directory, syncs it,
checks its size and digest, then renames it to `modem.img`. A failed
transfer may leave an unreferenced partial file. A fresh attempt
ignores it. Stop for review if a published image is damaged.

Use the verifier above for compact backups. It checks all nine logical
names in SHA256SUMS and the two store references in NV-BACKUP against
paths derived from validated digests. Recheck independently on the host
before staging. Generic checksum tools need standalone files.

## Offline recovery

```sh
python3 "$nv/stock-nv-store.py" materialize "$trial/nv-backup" "$new_dir" --store "$store"
(cd "$new_dir" && shasum -a 256 -c SHA256SUMS)
```

This creates a verified standalone directory without writing to the
phone. To create a compact copy from an existing standalone D1 rescue
backup, use `compact` in place of `materialize` with a new destination.
Both operations preserve their source. Neither renews backup freshness.
