# API Usage Guide

How to use the Google Drive S3 gateway from your application.

---

## 1. What this is

An **S3-compatible API** backed by Google Drive. Your app already knows how to
talk to S3 (you use R2 today), so this is a drop-in: same SDK, same operations,
different endpoint and keys.

```
Your app  ──S3 protocol──▶  rclone serve s3  ──▶  encryption  ──▶  Google Drive
```

You do **not** need the Google SDK, Google credentials, or OAuth. Your app only
ever sees a normal S3 endpoint.

---

## 2. Credentials

Copy these exactly.

| Setting | Value |
|---|---|
| **Endpoint (inside the Railway project)** | `http://eter-drive-api.railway.internal:8080` |
| **Endpoint (from anywhere else)** | `https://eter-drive-api-production.up.railway.app` |
| **Access key ID** | `2786bde41425b9865bef010aa6209ebe` |
| **Secret access key** | `bcd07e7bc46f9f97b53a5da4beb22d5ccfaef156a7da2d405a4ae3db608bc79a` |
| **Region** | `us-east-1` (any non-empty value works; it is ignored) |
| **Path-style addressing** | **`true` — REQUIRED** |
| **Signature version** | `s3v4` (AWS Signature V4) |

### There are two endpoints — same keys, same data

Both are fully functional. **The credentials are identical**; only the URL
differs. Railway gives every service a private hostname and a public domain,
and they are two routes to the same container.

| Endpoint | Reachable from | Use when |
|---|---|---|
| `http://eter-drive-api.railway.internal:8080` | **Only** other services in the `eternalgy-erp` Railway project | Your app runs on Railway in that project |
| `https://eter-drive-api-production.up.railway.app` | **Anywhere on the internet** | Laptop, VPS, another cloud, any external app |

**External apps CAN use this API** — the public endpoint is open to the
internet. Use the public URL for anything not running inside the Railway
project.

The private hostname is a network route, not an access restriction. From
outside Railway it simply fails to resolve:

```
$ nslookup eter-drive-api.railway.internal
** server can't find eter-drive-api.railway.internal: NXDOMAIN
```

That is expected behaviour, not a bug. Switch to the public URL and it works.

### What actually protects this API

**Only the key pair above.** There is no IP allowlist, no per-user accounts,
no rate limiting, and no way to issue temporary or scoped credentials.

| Who holds the keys | Safe? |
|---|---|
| Your server-side app only | **Yes** — same model as R2 |
| A browser or mobile app | **No** — keys are extractable from the bundle, granting full read/write to all video |

If a client-side app needs access, it must go through **your own backend**,
which holds the keys and proxies or signs requests. Do not ship these keys to
a browser or app store binary.

### How the endpoint maps to S3 URLs

The SDK builds URLs like this:

```
https://eter-drive-api-production.up.railway.app/video/myclip.mp4
                                                └────┬────┘ └─────┬─────┘
                                                  bucket          key
```

Path-style means the bucket is the first path segment. **Virtual-hosted style
(`https://video.endpoint/...`) does NOT work** — you must set path style.

---

## 3. Quick start

### Python (boto3)

```python
import boto3
from botocore.config import Config

s3 = boto3.client(
    "s3",
    endpoint_url="http://eter-drive-api.railway.internal:8080",
    aws_access_key_id="2786bde41425b9865bef010aa6209ebe",
    aws_secret_access_key="bcd07e7bc46f9f97b53a5da4beb22d5ccfaef156a7da2d405a4ae3db608bc79a",
    region_name="us-east-1",
    config=Config(
        signature_version="s3v4",
        s3={"addressing_style": "path"},
        # Needed with newer boto3 versions — see section 7.
        request_checksum_calculation="when_required",
        response_checksum_validation="when_required",
    ),
)
```

### Node.js (AWS SDK v3)

```javascript
import { S3Client } from "@aws-sdk/client-s3";

const s3 = new S3Client({
  endpoint: "http://eter-drive-api.railway.internal:8080",
  region: "us-east-1",
  forcePathStyle: true,              // REQUIRED
  credentials: {
    accessKeyId: "2786bde41425b9865bef010aa6209ebe",
    secretAccessKey: "bcd07e7bc46f9f97b53a5da4beb22d5ccfaef156a7da2d405a4ae3db608bc79a",
  },
});
```

### Go (aws-sdk-go-v2)

```go
cfg, err := config.LoadDefaultConfig(ctx,
    config.WithRegion("us-east-1"),
    config.WithCredentialsProvider(credentials.NewStaticCredentialsProvider(
        "2786bde41425b9865bef010aa6209ebe",
        "bcd07e7bc46f9f97b53a5da4beb22d5ccfaef156a7da2d405a4ae3db608bc79a",
        "",
    )),
)
client := s3.NewFromConfig(cfg, func(o *s3.Options) {
    o.BaseEndpoint = aws.String("http://eter-drive-api.railway.internal:8080")
    o.UsePathStyle = true            // REQUIRED
})
```

### CLI (rclone)

```bash
rclone config create drivetier s3 \
  provider Other \
  access_key_id 2786bde41425b9865bef010aa6209ebe \
  secret_access_key bcd07e7bc46f9f97b53a5da4beb22d5ccfaef156a7da2d405a4ae3db608bc79a \
  endpoint http://eter-drive-api.railway.internal:8080 \
  force_path_style true

rclone lsd drivetier:
```

### CLI (AWS CLI)

```bash
aws configure set aws_access_key_id 2786bde41425b9865bef010aa6209ebe
aws configure set aws_secret_access_key bcd07e7bc46f9f97b53a5da4beb22d5ccfaef156a7da2d405a4ae3db608bc79a
aws configure set region us-east-1

aws --endpoint-url http://eter-drive-api.railway.internal:8080 s3 ls
```

---

## 4. Operations

### 4.1 Create a bucket (do this once)

**This is required before you can store anything.** A bucket is a top-level
folder. Until it exists, every other operation fails with `NoSuchBucket`.

```python
s3.create_bucket(Bucket="video")
```

```javascript
import { CreateBucketCommand } from "@aws-sdk/client-s3";
await s3.send(new CreateBucketCommand({ Bucket: "video" }));
```

```bash
aws --endpoint-url http://eter-drive-api.railway.internal:8080 s3 mb s3://video
rclone mkdir drivetier:video
```

Bucket naming rules: lowercase letters, digits, hyphens. No dots, no uppercase.

Creating a bucket that already exists returns `BucketAlreadyExists` — harmless,
treat it as success.

---

### 4.2 Upload a file

**`ContentLength` is mandatory.** Without it the server returns
`MissingContentLength`. Some SDK versions set it automatically for simple
bodies; if you hit the error, set it explicitly.

```python
# From bytes
data = open("clip.mp4", "rb").read()
s3.put_object(
    Bucket="video",
    Key="2026/02/14/143022-a1b2c3.mp4",
    Body=data,
    ContentLength=len(data),          # REQUIRED
    ContentType="video/mp4",          # optional, stored by Drive
)

# From a file (boto3 sets ContentLength automatically)
s3.upload_file("clip.mp4", "video", "2026/02/14/143022-a1b2c3.mp4")
```

```javascript
import { PutObjectCommand } from "@aws-sdk/client-s3";
import { createReadStream, statSync } from "fs";

await s3.send(new PutObjectCommand({
  Bucket: "video",
  Key: "2026/02/14/143022-a1b2c3.mp4",
  Body: createReadStream("clip.mp4"),
  ContentLength: statSync("clip.mp4").size,   // REQUIRED
  ContentType: "video/mp4",
}));
```

```bash
aws --endpoint-url http://eter-drive-api.railway.internal:8080 \
    s3 cp clip.mp4 s3://video/2026/02/14/143022-a1b2c3.mp4
```

**Key format — use append-only keys.** There is no versioning, so overwriting a
key destroys the old bytes with no way back:

```
video/2026/02/14/143022-a1b2c3.mp4
      └─date────┘ └─time─┘ └uuid┘
```

---

### 4.3 Download / stream a file

```python
obj = s3.get_object(Bucket="video", Key="2026/02/14/143022-a1b2c3.mp4")
data = obj["Body"].read()
print(obj["ContentLength"], obj["ContentType"], obj.get("ETag"))
```

For large files, stream instead of loading everything into memory:

```python
body = s3.get_object(Bucket="video", Key=key)["Body"]
with open("out.mp4", "wb") as f:
    for chunk in body.iter_chunks(chunk_size=8 * 1024 * 1024):
        f.write(chunk)
```

---

### 4.4 Range requests (video seeking) — **the important one**

A video player that seeks to 00:47 sends `Range: bytes=<start>-<end>`. This is
what makes seeking fast instead of downloading the whole file.

```python
resp = s3.get_object(
    Bucket="video",
    Key="2026/02/14/143022-a1b2c3.mp4",
    Range="bytes=1000-1099",          # first 100 bytes starting at offset 1000
)
chunk = resp["Body"].read()           # exactly 100 bytes
print(resp["ContentRange"])           # "bytes 1000-1099/5242880"
```

```
ContentRange: bytes 1000-1099/5242880
              └─start┘└end┘└total─┘
```

**Verified behavior on this deployment:** correct bytes returned, correct
`ContentRange` header. Seeking works.

Note: the server returns **HTTP 200** with a `ContentRange` header rather than
the more common **206 Partial Content**. The bytes are correct, so most clients
work fine, but **if your player or CDN is strict about requiring 206, test it
specifically.** Rejecting non-206 responses is a real behavior in some players.

---

### 4.5 List files

```python
# One level, with a prefix
resp = s3.list_objects_v2(Bucket="video", Prefix="2026/02/", Delimiter="/")
for obj in resp.get("Contents", []):
    print(obj["Key"], obj["Size"])

# Paginated — always follow the continuation token
paginator = s3.get_paginator("list_objects_v2")
for page in paginator.paginate(Bucket="video", Prefix="2026/"):
    for obj in page.get("Contents", []):
        print(obj["Key"], obj["Size"])
```

**⚠️ Listings are eventually consistent.** If you upload and immediately list,
the new file may not appear yet. Track state in your own database instead of
trusting a list right after a write.

---

### 4.6 Check existence / metadata

```python
try:
    head = s3.head_object(Bucket="video", Key=key)
    print(head["ContentLength"], head["ContentType"], head["LastModified"])
except s3.exceptions.ClientError as e:
    if e.response["Error"]["Code"] in ("404", "NoSuchKey", "NotFound"):
        print("does not exist")
    else:
        raise
```

**Do not** use `list_objects` to check whether one file exists — it is slow and
eventually consistent. Use `head_object`.

---

### 4.7 Delete a file

```python
s3.delete_object(Bucket="video", Key=key)
```

Idempotent — deleting something that does not exist still returns success.

---

## 5. Complete working example

```python
"""Upload, verify, and seek — all in one runnable script."""
import boto3
from botocore.config import Config

ENDPOINT = "http://eter-drive-api.railway.internal:8080"
BUCKET = "video"

s3 = boto3.client(
    "s3",
    endpoint_url=ENDPOINT,
    aws_access_key_id="2786bde41425b9865bef010aa6209ebe",
    aws_secret_access_key="bcd07e7bc46f9f97b53a5da4beb22d5ccfaef156a7da2d405a4ae3db608bc79a",
    region_name="us-east-1",
    config=Config(
        signature_version="s3v4",
        s3={"addressing_style": "path"},
        request_checksum_calculation="when_required",
        response_checksum_validation="when_required",
    ),
)

# 1. ensure the bucket exists
try:
    s3.create_bucket(Bucket=BUCKET)
    print("created bucket")
except s3.exceptions.BucketAlreadyOwnedByYou:
    print("bucket already exists")
except s3.exceptions.BucketAlreadyExists:
    print("bucket already exists")

# 2. upload
key = "2026/02/14/143022-demo.mp4"
payload = bytes(range(256)) * 4096          # 1 MiB
s3.put_object(Bucket=BUCKET, Key=key, Body=payload, ContentLength=len(payload))
print("uploaded", len(payload), "bytes")

# 3. read a byte range (what a video player does when seeking)
resp = s3.get_object(Bucket=BUCKET, Key=key, Range="bytes=1000-1099")
chunk = resp["Body"].read()
print("range:", resp["ContentRange"])
assert chunk == payload[1000:1100], "range content mismatch"
print("range content verified")

# 4. clean up
s3.delete_object(Bucket=BUCKET, Key=key)
print("deleted")
```

---

## 6. Error reference

| Error | Cause | Fix |
|---|---|---|
| `NoSuchBucket` | Bucket not created | Run `create_bucket` first |
| `BucketAlreadyExists` | Bucket exists | Ignore, treat as success |
| `MissingContentLength` | No `Content-Length` on PUT | Pass `ContentLength=len(body)` |
| `NoSuchKey` | Object not found | Check the key; remember listings lag |
| `UnsupportedAlgorithm` | Request not SigV4 signed | Set `signature_version="s3v4"` |
| 403 `AccessDenied` | Wrong keys, or missing path style | Verify both keys; set path style `true` |
| `SSLError: EOF occurred in violation of protocol` | First request after a cold start | Retry once; it succeeds on the second attempt |
| `SignatureDoesNotMatch` | Clock skew or wrong secret | Sync your clock; re-copy the secret |
| Connection timeout / DNS failure (`NXDOMAIN`) | Using the private hostname from outside Railway | Use the public endpoint — external apps are supported |

---

## 7. Things that WILL bite you

**Path-style is required.** Without `forcePathStyle: true` /
`addressing_style: "path"`, you get signature or bucket errors.

**`ContentLength` on every put.** Not optional on this server.

**boto3 checksum settings.** Recent boto3 versions add trailing checksums that
this server does not handle. If you see failures on PUT:

```python
config=Config(
    request_checksum_calculation="when_required",
    response_checksum_validation="when_required",
)
```

**The private hostname only works inside Railway.** It is a network route, not
an access control. External apps use the public URL with the same keys.

**No versioning.** Overwriting a key destroys the old data permanently.
Use append-only keys.

**Eventually consistent listings.** Do not write-then-list. Track state in a DB.

**Retry transient failures.** A 403, 429, or 5xx can happen normally. Use
exponential backoff — 3 attempts with 1s/2s/4s delays is reasonable.

**No server-side copy for large files.** `CopyObject` on multi-GB objects fails
(rclone issue #7454). Re-upload instead of server-side copying large video.

**Latency is higher than R2.** Expect roughly 200–500 ms per operation instead
of ~20 ms. Fine for video; not fine for high-QPS hot paths.

**Google's limits.** 750 GB uploads per day per user, 1 TB project egress per
day. At 10 GB/day you are nowhere near either.

---

## 8. Encryption — what it means for you

Files are encrypted **before** they reach Google. You do not manage this; it is
transparent at the API level.

- Upload `video/clip.mp4` → stored on Drive as an opaque
  `jt7617qe573o5njghk8loejub8/4mnhse93qck07ie2hbnudo6634`
- Google sees encrypted blobs, not video
- Downloading through this API returns the original plaintext

**Consequence:** the two crypt passwords are the only way to decrypt your data.
They are stored in `RCLONE_CONF_B64` on Railway. If that config is lost, files
in Drive are unrecoverable. Keep a copy of the passwords somewhere safe.
