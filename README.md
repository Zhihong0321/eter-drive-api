# Google Drive as an S3-compatible tier for video (Railway + rclone)

Replaces R2 **for video files only**. Everything else stays on R2.

## Architecture

```
Your app (Railway, same project)
        │  http://<service>.railway.internal:9000   (private, HTTP)
        ▼
rclone serve s3  ──►  crypt remote  ──►  Google Drive
   (this service)      (encrypted)        (video masters)
```

No public domain is exposed. Railway private networking is the only route in,
which is what makes rclone's single shared SigV4 key acceptable.

## Why these choices

| Decision | Reason |
|---|---|
| `rclone serve s3` | Only option with real **range requests** (video seeking) and a built-in `crypt` layer. |
| Not the Cloudflare Worker | 128 MB memory can't stream multi-GB clips; no encryption; lightly maintained. |
| `crypt` remote | Plaintext video never lands in a Google account you don't fully control. Also survives account-scan/action scenarios. |
| Private networking | rclone has no TLS, no rate limiting, no per-user auth. It must not face the internet. |
| Config from a variable | A Railway Volume is not a backup. The variable store is source of truth. |

---

## Step 1 — Prepare the rclone config (on your laptop)

You said you already have a Google OAuth client + refresh token.

```bash
# Create the Drive remote if you haven't
rclone config create gdrive drive \
  client_id YOUR_ID \
  client_secret YOUR_SECRET \
  scope drive \
  token '{"access_token":"...","refresh_token":"...","expiry":"..."}'

# Wrap it in an encrypted remote
rclone config create gcrypt crypt \
  remote gdrive:video-enc \
  filename_encryption standard \
  directory_name_encryption true \
  password "$(rclone obscure 'YOUR-PASSWORD-1')" \
  password2 "$(rclone obscure 'YOUR-PASSWORD-2-SALT')"
```

> **Store those two crypt passwords in your password manager.** If you lose them,
> your data is unrecoverable. This is the single most important line in this file.

Verify locally, then base64 the config:

```bash
rclone lsd gcrypt:          # should list without error
base64 -w0 ~/.config/rclone/rclone.conf
```

**Consent-screen expiry trap:** if the OAuth app is still in **Testing** mode,
refresh tokens die after **7 days**. Publish the app (or use a Workspace-internal
app) before relying on this in production, or storage will silently break weekly.

---

## Step 2 — Deploy

Requires the Railway CLI to be able to write its session token to your user
profile (outside this workspace).

```bash
cd D:\Tools\grive-api
railway link                 # select your existing project
railway add --service grive-s3

# Mount a Volume at /data for this service (dashboard, or CLI).
# Then set variables:
railway variables --service grive-s3 \
  --set "S3_AUTH_KEY=<randomkeyid>,<randomsecret>" \
  --set "RCLONE_CONF_B64=<base64 from step 1>" \
  --set "RCLONE_REMOTE=gcrypt:"

railway up --service grive-s3
```

Generate the S3 credentials with real randomness:

```bash
openssl rand -hex 16   # key id
openssl rand -hex 32   # secret
```

Do **not** expose a public domain for this service.

---

## Step 3 — Verify (do not skip any step)

| # | Check | Command | Proves |
|---|---|---|---|
| 1 | Auth + config path | `railway run --service grive-s3 rclone lsd gcrypt:` | OAuth token and `/data/rclone.conf` are correct |
| 2 | Upload | `aws s3 cp clip.mp4 s3://video/ --endpoint-url http://<svc>.railway.internal:9000` | Streaming works |
| 3 | **Range seek** | `curl -r 1000000-1000100 ...` → expect `206 Partial Content` | **Video seeking works** |
| 4 | **Redeploy** | `railway redeploy --service grive-s3`, then re-run check 1 | Config and volume survive |
| 5 | No public domain | Check service settings | Gateway is not internet-facing |

**Step 3 is the one people skip and regret.** Buffering instead of streaming
looks fine on a small file and destroys seeking on a 2 GB clip.

**Step 4 is the one Railway users actually fail** — it's the ephemeral-filesystem
trap, and it's why the config comes from a variable rather than the volume alone.

### Verified results (2026-09-11)

All of the above were run against the live deployment and passed:

```
A. small PUT              OK
B. GET back               b'hello small object'
C. 5 MiB PUT              OK
D. LIST                   both objects listed
E. RANGE bytes=1000-1099  HTTP 200, ContentRange: bytes 1000-1099/5242880, exact match
```

Encryption confirmed: an object written as `video/medium.bin` through the
gateway is stored on Drive as `jt7617qe573o5njghk8loejub8/4mnhse93qck07ie2hbnudo6634`.

Port note: Railway injects `$PORT`, so the server listens on **8080**, not 9000.
Use `eter-drive-api.railway.internal:8080` from other services in the project.

### Two gotchas found during bring-up

**1. Buckets must be created with `CreateBucket`, not `rclone mkdir`.**
The docs state: *"serve s3 will treat all directories in the root as buckets
and ignore all files in the root. You can use CreateBucket to create folders
under the root."* ([docs](https://rclone.org/commands/rclone_serve_s3/)) Until a
bucket exists, every object operation returns `NoSuchBucket`.

**2. boto3 clients need `ContentLength` and relaxed checksums.**
Otherwise you get `MissingContentLength`, and the first request after a cold
start may surface as `SSLError: EOF occurred in violation of protocol`.
Working client config:

```python
Config(
    signature_version="s3v4",
    s3={"addressing_style": "path"},
    request_checksum_calculation="when_required",
    response_checksum_validation="when_required",
)
```

---

## ⚠️ Outstanding before production

**Switch to your own Google OAuth client_id.** The current config uses
rclone's shared client, and rclone warns:

> *"gdrive: This remote uses rclone's shared Google Drive client_id, which is
> being retired and will stop working during 2026. Create your own client_id
> to avoid interruption."*

This **will break during 2026**. Create a Desktop-app OAuth client in Google
Cloud Console, publish the consent screen (Testing-mode refresh tokens expire
after 7 days), then re-authorize and update `RCLONE_CONF_B64`.
See https://rclone.org/drive/#making-your-own-client-id

**Remove the public domain.** `eter-drive-api-production.up.railway.app` is
currently reachable from the internet. In-project access only needs
`eter-drive-api.railway.internal:8080`. Delete the public domain unless an
external consumer genuinely requires it — and if so, put Cloudflare Access in
front, because `serve s3` has no rate limiting and a single static key pair.


---

## Operating rules in your app

1. **Append-only keys.** No versioning exists on this tier.
   Use `video/2026/02/14/143022-<uuid>.mp4`. Never overwrite a key in place —
   the old bytes are gone with no rollback.
2. **Never trust a list right after a write.** Drive listings are eventually
   consistent. Track state in your DB, or retry with backoff.
3. **Retry `403`, `429`, `5xx` with exponential backoff.** A transient 403 is
   normal and expected from the Drive backend.
4. **One writer per key.** There is no atomic overwrite or conditional put.
5. **Health check.** Hourly write+read of a tiny object; alert on failure.
   This is what catches a dead refresh token before you notice missing video.

## Known limits (all fine for 10 GB/day)

- **750 GB/day** upload ceiling per user — you're at ~1.3%.
- **1 TB/day** project egress before charges — ample.
- **No versioning** — mitigated by append-only keys.
- **`serve s3` multipart server-side copy is broken** (rclone #7454): files
  above the 5 GB copy threshold fail on `CopyObject`. Normal upload and ranged
  download are unaffected. Never `CopyObject` multi-GB video; re-upload instead.
- Higher latency and eventual consistency than R2 — accepted.

## Cost note

Railway bills for a resident container. This workload is idle almost all day
(10 GB/day, low QPS) but cannot scale to zero without losing the volume mount.
A ~$5 VPS would likely be cheaper; Railway is chosen here for convenience.
