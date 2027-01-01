import csv
import glob
import io
import os
import re
import shutil
from datetime import datetime
import pandas as pd


def limpiar_csv(path):
    with open(path, 'rb') as f:
        raw = f.read()

    texto = None
    for enc in ('utf-8-sig', 'utf-8', 'latin-1'):
        try:
            texto = raw.decode(enc)
            break
        except UnicodeDecodeError:
            continue
    if texto is None:
        return None, "error: no decodificable"

    texto = texto.replace('\ufeff', '').replace('ï»¿', '')

    conflictos = 0
    clean_lines = []
    for line in texto.splitlines():
        if line.lstrip().startswith(('<<<<<<<', '>>>>>>>', '=======')):
            conflictos += 1
            continue
        if line.strip():
            clean_lines.append(line)

    if not clean_lines:
        return None, f"sin líneas válidas tras quitar {conflictos} marcadores"

    sep = ','
    for line in clean_lines[:50]:
        low = line.lower()
        if 'fecha' in low and 'retailer' in low:
            sep = ';' if line.count(';') > line.count(',') else ','
            break

    reader = csv.reader(io.StringIO('\n'.join(clean_lines)), delimiter=sep)
    current_header = None
    canonical_order = []
    records = []
    enc_dup = 0
    descartadas = 0

    for row in reader:
        if not row or not any(c.strip() for c in row):
            continue
        first = row[0].strip()
        first_low = first.lower()
        if first.startswith(('<<<<<<<', '>>>>>>>', '=======')):
            conflictos += 1
            continue

        row_norm = [c.strip().lower() for c in row]
        if first_low == 'fecha' and 'retailer' in row_norm:
            if current_header is None:
                canonical_order = list(row_norm)
            else:
                enc_dup += 1
                for col in row_norm:
                    if col and col not in canonical_order:
                        canonical_order.append(col)
            current_header = row_norm
            continue

        if current_header is None or not re.match(r'^\d{4}-\d{2}-\d{2}$', first):
            descartadas += 1
            continue

        rec = {}
        for idx, col_name in enumerate(current_header):
            if col_name:
                rec[col_name] = row[idx].strip() if idx < len(row) else ''
        records.append(rec)

    if not canonical_order or not records:
        return None, (
            f"sin datos rescatables (conflictos={conflictos}, "
            f"enc_dup={enc_dup}, descartadas={descartadas})"
        )

    df = pd.DataFrame(records).fillna('')
    cols = [c for c in canonical_order if c in df.columns] + [
        c for c in df.columns if c not in canonical_order
    ]
    df = df[cols]

    antes = len(df)
    if {'fecha', 'retailer'}.issubset(df.columns):
        sku_s = df['sku'] if 'sku' in df.columns else pd.Series('', index=df.index)
        nom_s = df['nombre'] if 'nombre' in df.columns else pd.Series('', index=df.index)
        df['_key'] = sku_s.where(sku_s != '', nom_s)

        if 'precio_oferta' in df.columns:
            df['_has_price'] = (df['precio_oferta'] != '').astype(int)
            df['_ord'] = range(len(df))
            df = df.sort_values(['_has_price', '_ord'])

        df = df.drop_duplicates(subset=['fecha', 'retailer', '_key'], keep='last')
        df = df.sort_values(['fecha', 'retailer', '_key']).drop(
            columns=[c for c in ('_key', '_has_price', '_ord') if c in df.columns]
        ).reset_index(drop=True)

    return df, {
        'conflictos': conflictos,
        'enc_dup': enc_dup,
        'descartadas': descartadas,
        'dups': antes - len(df),
        'finales': len(df),
        'min_fecha': df['fecha'].min(),
        'max_fecha': df['fecha'].max(),
        'cols': len(df.columns),
    }


def main():
    stamp = datetime.now().strftime('%Y%m%d_%H%M%S')
    backup_dir = f'backup_csv_{stamp}'
    os.makedirs(backup_dir, exist_ok=True)

    archivos = [
        p for p in sorted(glob.glob('historico_*.csv'))
        if '.backup.' not in p.lower()
    ]

    for path in archivos:
        shutil.copy2(path, os.path.join(backup_dir, os.path.basename(path)))
        df, info = limpiar_csv(path)
        if df is None:
            print(f"[REVISAR MANUALMENTE] {path}: {info}")
            continue
        df.to_csv(path, index=False, encoding='utf-8')
        print(f"[OK] {path}: {info}")

    print(f"\nRespaldo original guardado en: {backup_dir}")


if __name__ == '__main__':
    main()
