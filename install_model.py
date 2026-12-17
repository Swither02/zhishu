"""Download only the pinned model data. No remote Python code is loaded."""
from hashlib import sha256,sha1
from pathlib import Path
import requests

ROOT=Path(__file__).resolve().parent/'.models'
VERSION='75c43b069aac4d136ba6bc1122f995fedcfd2781'
FILES={'onnx/model_quantized.onnx':'15b717c382bcb518ba457b93ea6850ede7f4f1cd8937454aa06972366cd19bcc',
       'tokenizer.json':'cdb3043fc938fc918c06e66cf704c2ba58f88747'}

def digest(data,name):
    if name.endswith('.onnx'):
        return sha256(data).hexdigest()
    return sha1(f'blob {len(data)}\0'.encode()+data).hexdigest()

if __name__=='__main__':
    ROOT.mkdir(exist_ok=True)
    for name,expected in FILES.items():
        path=ROOT/Path(name).name
        if not path.exists() or digest(path.read_bytes(),name)!=expected:
            url=f'https://huggingface.co/Xenova/bge-small-zh-v1.5/resolve/{VERSION}/{name}'
            r=requests.get(url,timeout=(15,70))
            if r.status_code!=200 or digest(r.content,name)!=expected:
                raise SystemExit(f'{name} HTTP {r.status_code}, cannot verify model data')
            path.write_bytes(r.content)
        print(path.name,path.stat().st_size,'verified')
