import os
import qrcode


def generate_activity_qr(token, upload_dir, base_url="http://127.0.0.1:10087"):
    os.makedirs(upload_dir, exist_ok=True)
    url = f"{base_url}/volunteer/checkin?token={token}"
    img = qrcode.make(url)
    path = os.path.join(upload_dir, f"qr_{token}.png")
    img.save(path)
    return path, url
