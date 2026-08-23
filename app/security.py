import hmac
import hashlib
from fastapi import Request, HTTPException

async def verify_github_signature(request: Request, webhook_secret: str) -> bytes:
    body = await request.body()
    if not webhook_secret:
        return body

    signature_header = request.headers.get("x-hub-signature-256")
    if not signature_header:
        raise HTTPException(status_code=401, detail="Missing signature")

    hash_object = hmac.new(webhook_secret.encode("utf-8"), msg=body, digestmod=hashlib.sha256)
    expected_signature = "sha256=" + hash_object.hexdigest()

    if not hmac.compare_digest(expected_signature, signature_header):
        raise HTTPException(status_code=403, detail="Invalid signature")
    
    return body