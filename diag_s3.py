"""Diagnose the eter-drive-api S3 gateway."""
import sys, traceback

try:
    import boto3
    from botocore.config import Config
except ImportError:
    print("boto3 missing"); sys.exit(1)

ENDPOINT = "https://eter-drive-api-production.up.railway.app"
KEY = "2786bde41425b9865bef010aa6209ebe"
SECRET = "bcd07e7bc46f9f97b53a5da4beb22d5ccfaef156a7da2d405a4ae3db608bc79a"

cfg = Config(
    signature_version="s3v4",
    s3={"addressing_style": "path"},
    connect_timeout=15,
    read_timeout=60,
    retries={"max_attempts": 1},
)

s3 = boto3.client(
    "s3",
    endpoint_url=ENDPOINT,
    aws_access_key_id=KEY,
    aws_secret_access_key=SECRET,
    region_name="us-east-1",
    config=cfg,
)

print("=== 1. list buckets (signed GET /) ===")
try:
    r = s3.list_buckets()
    print("OK:", [b["Name"] for b in r.get("Buckets", [])])
except Exception as e:
    print("FAIL:", type(e).__name__)
    print(str(e)[:800])

BUCKET = "video"

print()
print(f"=== 1b. CreateBucket '{BUCKET}' via the S3 API ===")
print("(docs: serve s3 treats root directories as buckets;")
print(" CreateBucket is the supported way to create one)")
try:
    s3.create_bucket(Bucket=BUCKET)
    print("CreateBucket OK")
except Exception as e:
    print("CreateBucket result:", type(e).__name__)
    print(str(e)[:500])

print()
print("=== 1c. list buckets again ===")
try:
    r = s3.list_buckets()
    print("OK:", [b["Name"] for b in r.get("Buckets", [])])
except Exception as e:
    print("FAIL:", type(e).__name__)
    print(str(e)[:500])

print()
print(f"=== 2. put a small object into '{BUCKET}' ===")
try:
    s3.put_object(Bucket=BUCKET, Key="hello.txt", Body=b"hello from boto3")
    print("PUT OK")
except Exception as e:
    print("PUT FAIL:", type(e).__name__)
    print(str(e)[:800])

print()
print("=== 3. list objects ===")
try:
    r = s3.list_objects_v2(Bucket=BUCKET)
    print("OK:", [o["Key"] for o in r.get("Contents", [])])
except Exception as e:
    print("FAIL:", type(e).__name__)
    print(str(e)[:800])

print()
print("=== 4. get it back ===")
try:
    r = s3.get_object(Bucket=BUCKET, Key="hello.txt")
    print("GOT:", r["Body"].read())
except Exception as e:
    print("FAIL:", type(e).__name__)
    print(str(e)[:800])

print()
print("=== 5. RANGE REQUEST (the video-seek test) ===")
try:
    body = bytes(range(256)) * 4096  # 1 MiB, deterministic
    s3.put_object(Bucket=BUCKET, Key="range.bin", Body=body)
    print("uploaded 1 MiB range.bin")
    r = s3.get_object(Bucket=BUCKET, Key="range.bin", Range="bytes=1000-1099")
    got = r["Body"].read()
    status = r.get("ResponseMetadata", {}).get("HTTPStatusCode")
    print("HTTP status:", status, "(206 = partial content, correct)")
    print("ContentRange:", r.get("ContentRange"))
    print("bytes returned:", len(got))
    print("RANGE MATCHES:", got == body[1000:1100])
except Exception as e:
    print("RANGE FAIL:", type(e).__name__)
    print(str(e)[:800])
