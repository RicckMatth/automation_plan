"""Import a batch into an isolated, ignored workspace folder."""
from pathlib import Path,PurePosixPath
import re,secrets,shutil
import engine
BASE=Path(__file__).resolve().parent/'workspace_data'/'imports'
MAX_BATCH=80*1024*1024

def import_files(files,names):
    if not 1<=len(files)<=200 or len(files)!=len(names): raise ValueError('Selecione de 1 a 200 arquivos XLSX ou PDF.')
    BASE.mkdir(parents=True,exist_ok=True)
    if sum(1 for p in BASE.iterdir() if p.is_dir())>=20: raise ValueError('Limite de 20 importações. Remova lotes antigos pelo terminal.')
    root=BASE/secrets.token_hex(12);root.mkdir()
    total=0;seen=set()
    try:
        for uploaded,name in zip(files,names):
            if not isinstance(name,str) or len(name)>240 or '\\' in name or ':' in name or name.startswith('/') or any(p in ('','.','..') for p in name.split('/')): raise ValueError('Caminho de arquivo inválido.')
            path=PurePosixPath(name)
            if path.suffix.lower() not in ('.xlsx','.pdf') or any(p.startswith('.') or p.startswith('~$') for p in path.parts) or any(ord(c)<32 for c in name): raise ValueError('Importe somente XLSX e PDF comuns.')
            if name.casefold() in seen: raise ValueError('Nome duplicado na importação.')
            seen.add(name.casefold())
            dest=root.joinpath(*path.parts);dest.parent.mkdir(parents=True,exist_ok=True)
            size=0
            with dest.open('xb') as f:
                while True:
                    chunk=uploaded.stream.read(1024*1024)
                    if not chunk: break
                    size+=len(chunk);total+=len(chunk)
                    if size>engine.MAX_FILE or total>MAX_BATCH: raise ValueError('Limite de 20 MB por arquivo e 80 MB por lote.')
                    f.write(chunk)
            if path.suffix.lower()=='.xlsx':
                w=engine.load(dest);w.close()
            else:
                from pypdf import PdfReader
                reader=PdfReader(dest)
                if reader.is_encrypted or not 1<=len(reader.pages)<=20:raise ValueError('PDF protegido ou acima de 20 páginas.')
        _,inventory=engine.scan(root)
        if any(i.get('error') for i in inventory): raise ValueError('Importação contém arquivo inválido.')
        return {'path':str(root),'files':inventory}
    except Exception:
        shutil.rmtree(root,ignore_errors=True)
        raise
