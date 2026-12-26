"""Download the official dataset into data/raw (the raw files are not committed)."""
import io
import sys
import urllib.request
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from nightpulse import config as C  # noqa: E402

C.RAW.mkdir(parents=True, exist_ok=True)
with urllib.request.urlopen(C.DATASET_URL) as resp:
    zipfile.ZipFile(io.BytesIO(resp.read())).extractall(C.RAW)
print("Dataset saved to", C.RAW)
