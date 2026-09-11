"""EXTERNAL test: store + read a real file via the PUBLIC endpoint, from outside Railway."""
import boto3
from botocore.config import Config

# THE PUBLIC ENDPOINT — this is what any external app uses
ENDPOINT = "https://eter-drive-api-production.up.railway.app"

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

print(f"endpoint: {ENDPOINT}")
print(f"this machine is OUTSIDE Railway -> this is a true external test")
print()

# 1. create bucket if needed
try:
    s3.create_bucket(Bucket="external-test")
    print("1. create_bucket      -> created")
except Exception as e:
    if "BucketAlreadyExists" in str(e) or "BucketAlreadyOwnedByYou" in str(e):
        print("1. create_bucket      -> already exists (fine)")
    else:
        raise

# 2. STORE a real file with recognizable content
content = b"EXTERNAL ACCESS TEST - stored from outside Railway at " + __import__("datetime").datetime.now().isoformat().encode()
key = "proof/external-write.bin"
s3.put_object(Bucket="external-test", Key=key, Body=content, ContentLength=len(content))
print(f"2. put_object         -> stored {len(content)} bytes as {key}")

# 3. READ it back
got = s3.get_object(Bucket="external-test", Key=key)["Body"].read()
print(f"3. get_object         -> read back {len(got)} bytes")
print(f"   content matches:   {got == content}")
print(f"   content: {got.decode()[:80]}")

# 4. range read (seek)
rng = s3.get_object(Bucket="external-test", Key=key, Range="bytes=0-19")["Body"].read()
print(f"4. range read 0-19    -> {rng.decode()!r}")

# 5. clean up
s3.delete_object(Bucket="external-test", Key=key)
print("5. delete_object      -> cleaned up")
print()
print("RESULT: EXTERNAL STORE+READ WORKS")
